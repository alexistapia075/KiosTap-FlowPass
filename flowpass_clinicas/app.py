"""FlowPass Clínicas: standalone administrative scheduling and cashier app.

Intentionally separate DB, authentication and HTTP surface from KiosTap/FlowPass.
NOT an EHR; never store clinical notes, symptoms, diagnosis, vitals or prescriptions.
One independently deployed clinic per database in this first release.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("FLOWPASS_CLINICAS_DB", str(ROOT / "data" / "clinicas.sqlite3"))).resolve()
COOKIE_SECURE = os.getenv("FLOWPASS_CLINICAS_HTTPS", "0") == "1"
SESSION_SECONDS = 8 * 3600
VALID_ROLES = {"admin", "reception", "professional"}
VALID_STATES = {"scheduled", "checked_in", "completed", "cancelled", "no_show"}
ALLOWED_ACTIONS = {
    "scheduled": {"checked_in", "cancelled", "no_show"},
    "checked_in": {"completed", "cancelled", "no_show"},
    "completed": set(), "cancelled": set(), "no_show": set()
}
_PASSWORD_ROUNDS = 390000
_lock = threading.RLock()
_login_attempts: dict[str, list[float]] = {}

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(
 id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','reception','professional')),
 password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
 token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
 csrf TEXT NOT NULL, expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sessions_exp ON sessions(expires_at);
CREATE TABLE IF NOT EXISTS services(
 id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, minutes INTEGER NOT NULL,
 price_cents INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS bookings(
 id TEXT PRIMARY KEY, client_alias TEXT NOT NULL, service_id TEXT NOT NULL REFERENCES services(id),
 professional_id TEXT NOT NULL REFERENCES users(id), day TEXT NOT NULL,
 start_time TEXT NOT NULL, end_minute INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('scheduled','checked_in','completed','cancelled','no_show')),
 created_by TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_bookings_day ON bookings(day,professional_id);
CREATE TABLE IF NOT EXISTS payments(
 id TEXT PRIMARY KEY, booking_id TEXT NOT NULL UNIQUE REFERENCES bookings(id),
 amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
 method TEXT NOT NULL CHECK(method IN ('cash','card','transfer')),
 created_by TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit(
 id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id TEXT, action TEXT NOT NULL,
 target_type TEXT NOT NULL, target_id TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
 BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
 BEGIN SELECT RAISE(ABORT,'audit is append-only'); END;
CREATE TRIGGER IF NOT EXISTS payment_no_update BEFORE UPDATE ON payments
 BEGIN SELECT RAISE(ABORT,'payments are append-only'); END;
CREATE TRIGGER IF NOT EXISTS payment_no_delete BEFORE DELETE ON payments
 BEGIN SELECT RAISE(ABORT,'payments are append-only'); END;
"""

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=10000")
    return c

@contextmanager
def transaction():
    with _lock:
        c = connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

def initialize():
    with transaction() as c:
        c.executescript(SCHEMA)

def hash_password(password: str) -> str:
    if not 12 <= len(password) <= 256:
        raise ValueError("La contraseña debe tener entre 12 y 256 caracteres")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PASSWORD_ROUNDS)
    return f"pbkdf2_sha256:{_PASSWORD_ROUNDS}:{salt.hex()}:{digest.hex()}"

def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, rounds, salt, expected = stored.split(":")
        if algorithm != "pbkdf2_sha256" or int(rounds) > 1000000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(actual, bytes.fromhex(expected))
    except (ValueError, TypeError):
        return False

def audit(c, actor: str | None, action: str, kind: str, target: str):
    c.execute(
        "INSERT INTO audit(actor_id,action,target_type,target_id,created_at) VALUES(?,?,?,?,?)",
        (actor, action, kind, target, stamp()),
    )

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Login(Strict):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=1, max_length=256)

class StaffInput(Strict):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=2, max_length=80)
    role: str = Field(pattern=r"^(reception|professional)$")
    password: str = Field(min_length=12, max_length=256)

class ServiceInput(Strict):
    name: str = Field(min_length=2, max_length=70)
    minutes: int = Field(ge=10, le=240)
    price_cents: int = Field(ge=0, le=10000000)

class BookingInput(Strict):
    client_alias: str = Field(min_length=2, max_length=70)
    service_id: str
    professional_id: str
    day: date
    start_time: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

class StatusInput(Strict):
    status: str = Field(pattern=r"^(checked_in|completed|cancelled|no_show)$")

class ChargeInput(Strict):
    method: str = Field(pattern=r"^(cash|card|transfer)$")

def private(data, status=200):
    return JSONResponse(data, status_code=status, headers={
        "Cache-Control": "no-store, max-age=0",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, nofollow",
    })

app = FastAPI(title="FlowPass Clínicas", docs_url=None, redoc_url=None, openapi_url=None)

@app.on_event("startup")
def startup():
    initialize()
    # A publicly reachable free instance is demonstration-only. It cannot be
    # used to capture actual patient details and is intentionally disposable.
    if os.getenv("FLOWPASS_CLINICAS_DEMO") == "1":
        username = os.getenv("FLOWPASS_CLINICAS_DEMO_ADMIN_USER", "")
        password = os.getenv("FLOWPASS_CLINICAS_DEMO_ADMIN_PASSWORD", "")
        if not username or not password:
            raise RuntimeError("Public demo requires explicit administrator credentials")
        with connect() as c:
            exists = c.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone()
        if not exists:
            bootstrap(username, "Administrador de prueba", password)

@app.middleware("http")
async def headers(req: Request, call_next):
    response = await call_next(req)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = ("default-src 'self'; script-src 'self'; style-src 'self'; "
         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    response.headers["Cache-Control"] = "no-store"
    return response

@app.get("/")
def home():
    return FileResponse(ROOT / "static" / "index.html", media_type="text/html",
                        headers={"Cache-Control": "no-store"})

@app.get("/app.js")
def javascript():
    return FileResponse(ROOT / "static" / "app.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-store"})

@app.get("/app.css")
def stylesheet():
    return FileResponse(ROOT / "static" / "app.css", media_type="text/css",
                        headers={"Cache-Control": "no-store"})

def current_user(req: Request, require_csrf=False):
    token = req.cookies.get("fc_session", "")
    if not token:
        raise HTTPException(401, "Inicia sesión")
    with connect() as c:
        row = c.execute(
            """SELECT u.id,u.username,u.name,u.role,s.csrf FROM sessions s
               JOIN users u ON u.id=s.user_id
               WHERE s.token_hash=? AND s.expires_at>? AND u.active=1""",
            (hashlib.sha256(token.encode()).hexdigest(), int(time.time())),
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Sesión vencida")
    if require_csrf and not hmac.compare_digest(req.headers.get("x-csrf-token", ""), row["csrf"]):
        raise HTTPException(403, "CSRF inválido")
    return dict(row)

def member(req, *roles, write=False):
    u = current_user(req, require_csrf=write)
    if roles and u["role"] not in roles:
        raise HTTPException(403, "Permiso insuficiente")
    return u

@app.post("/api/login")
def login(body: Login, req: Request):
    # Bound attempts per IP and user; still requires external rate limiter at edge.
    key = req.client.host + ":" + body.username.lower() if req.client else body.username.lower()
    now = time.monotonic()
    attempts = [t for t in _login_attempts.get(key, []) if now - t < 300]
    if len(attempts) >= 8:
        raise HTTPException(429, "Demasiados intentos, vuelve más tarde")
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE username=? AND active=1", (body.username.lower(),)).fetchone()
    if not row or not verify_password(body.password, row["password_hash"]):
        attempts.append(now)
        _login_attempts[key] = attempts
        raise HTTPException(401, "Credenciales inválidas")
    _login_attempts.pop(key, None)
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    with transaction() as c:
        c.execute("DELETE FROM sessions WHERE expires_at<?", (int(time.time()),))
        c.execute("INSERT INTO sessions(token_hash,user_id,csrf,expires_at) VALUES(?,?,?,?)",
                  (hashlib.sha256(token.encode()).hexdigest(), row["id"], csrf,
                   int(time.time()) + SESSION_SECONDS))
        audit(c, row["id"], "login", "session", row["id"])
    response = private({"user": {"id": row["id"], "name": row["name"], "role": row["role"]}, "csrf": csrf})
    response.set_cookie("fc_session", token, max_age=SESSION_SECONDS,
                        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/")
    return response

@app.get("/api/health")
def clinic_health():
    # No database names or credentials in health response.
    with connect() as c:
        c.execute("SELECT 1").fetchone()
    return private({"status":"ok","demo":os.getenv("FLOWPASS_CLINICAS_DEMO")=="1"})


@app.get("/api/session")
def session(req: Request):
    u = current_user(req)
    return private({"user": {k: u[k] for k in ("id","name","role")}, "csrf": u["csrf"]})

@app.post("/api/logout")
def logout(req: Request):
    u = member(req, write=True)
    token = req.cookies.get("fc_session")
    with transaction() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (hashlib.sha256(token.encode()).hexdigest(),))
        audit(c, u["id"], "logout", "session", u["id"])
    response = private({"ok": True})
    response.delete_cookie("fc_session", path="/")
    return response

@app.get("/api/staff")
def staff(req: Request):
    member(req)
    with connect() as c:
        staff_rows = [dict(x) for x in c.execute("SELECT id,name,role,active FROM users WHERE role='professional' OR role='reception' ORDER BY name")]
    return private({"staff": staff_rows})

@app.post("/api/staff")
def add_staff(req: Request, body: StaffInput):
    u = member(req, "admin", write=True)
    if os.getenv("FLOWPASS_CLINICAS_DEMO") == "1" and not body.name.startswith("TEST-"):
        raise HTTPException(422, "Utiliza exclusivamente nombres ficticios que empiecen por TEST-")
    identity = uuid4().hex
    try:
        with transaction() as c:
            c.execute("INSERT INTO users(id,username,name,role,password_hash,active,created_at) VALUES(?,?,?,?,?,1,?)",
                      (identity, body.username.lower(), body.name.strip(), body.role, hash_password(body.password), stamp()))
            audit(c, u["id"], "created", "staff", identity)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Usuario ya registrado")
    return private({"id": identity}, 201)

@app.get("/api/services")
def services(req: Request):
    member(req)
    with connect() as c:
        rows = [dict(x) for x in c.execute("SELECT id,name,minutes,price_cents,active FROM services ORDER BY name")]
    return private({"services": rows})

@app.post("/api/services")
def add_service(req: Request, body: ServiceInput):
    u = member(req, "admin", write=True)
    identity = uuid4().hex
    try:
        with transaction() as c:
            c.execute("INSERT INTO services(id,name,minutes,price_cents,active) VALUES(?,?,?,?,1)",
                      (identity, body.name.strip(), body.minutes, body.price_cents))
            audit(c, u["id"], "created", "service", identity)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Servicio ya registrado")
    return private({"id": identity}, 201)

def minute_of_day(clock):
    hour, minute = clock.split(":")
    return int(hour) * 60 + int(minute)

@app.get("/api/bookings")
def bookings(req: Request, day: date):
    u = member(req)
    with connect() as c:
        rows = [dict(x) for x in c.execute(
            """SELECT b.id,b.client_alias,b.day,b.start_time,b.end_minute,b.status,
                      b.professional_id,u.name AS professional,s.name AS service,s.price_cents,
                      p.id AS payment_id
               FROM bookings b JOIN services s ON s.id=b.service_id
               JOIN users u ON u.id=b.professional_id
               LEFT JOIN payments p ON p.booking_id=b.id
               WHERE b.day=? AND (?!='professional' OR b.professional_id=?)
               ORDER BY b.start_time""",
            (day.isoformat(), u["role"], u["id"])) ]
    return private({"bookings": rows})

@app.post("/api/bookings")
def add_booking(req: Request, body: BookingInput):
    u = member(req, "admin", "reception", write=True)
    if os.getenv("FLOWPASS_CLINICAS_DEMO") == "1" and not re.fullmatch(r"TEST-[A-Z0-9-]{3,32}", body.client_alias):
        raise HTTPException(422, "En esta prueba solo se admiten folios ficticios, ejemplo TEST-001")
    start = minute_of_day(body.start_time)
    if start < 6 * 60 or start > 22 * 60:
        raise HTTPException(422, "Fuera del horario operativo de 06:00 a 22:00")
    identity = uuid4().hex
    with transaction() as c:
        service = c.execute("SELECT minutes FROM services WHERE id=? AND active=1", (body.service_id,)).fetchone()
        pro = c.execute("SELECT id FROM users WHERE id=? AND role='professional' AND active=1",
                        (body.professional_id,)).fetchone()
        if not service or not pro:
            raise HTTPException(422, "Servicio o profesional no disponible")
        end = start + service["minutes"]
        if end > 23 * 60:
            raise HTTPException(422, "La cita rebasa el cierre")
        conflict = c.execute(
            """SELECT 1 FROM bookings WHERE professional_id=? AND day=?
               AND status NOT IN ('cancelled','no_show')
               AND ? < end_minute
               AND (CAST(substr(start_time,1,2) AS INT)*60 + CAST(substr(start_time,4,2) AS INT)) < ?""",
            (body.professional_id, body.day.isoformat(), start, end),
        ).fetchone()
        if conflict:
            raise HTTPException(409, "El profesional ya tiene una cita en ese horario")
        c.execute(
            """INSERT INTO bookings(id,client_alias,service_id,professional_id,day,start_time,
               end_minute,status,created_by,created_at)
               VALUES(?,?,?,?,?,?,?,'scheduled',?,?)""",
            (identity, body.client_alias.strip(), body.service_id, body.professional_id,
             body.day.isoformat(), body.start_time, end, u["id"], stamp()),
        )
        audit(c, u["id"], "created", "booking", identity)
    return private({"id": identity}, 201)

@app.post("/api/bookings/{booking_id}/status")
def update_booking(req: Request, booking_id: str, body: StatusInput):
    u = member(req, "admin", "reception", "professional", write=True)
    with transaction() as c:
        row = c.execute("SELECT professional_id,status FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Cita no encontrada")
        if u["role"] == "professional" and row["professional_id"] != u["id"]:
            raise HTTPException(403, "Cita asignada a otro profesional")
        if u["role"] == "professional" and body.status != "completed":
            raise HTTPException(403, "Solo puedes marcar tu cita como completada")
        if body.status not in ALLOWED_ACTIONS[row["status"]]:
            raise HTTPException(409, "Cambio de estado no permitido")
        c.execute("UPDATE bookings SET status=? WHERE id=?", (body.status, booking_id))
        audit(c, u["id"], body.status, "booking", booking_id)
    return private({"status": body.status})

@app.post("/api/bookings/{booking_id}/charge")
def charge(req: Request, booking_id: str, body: ChargeInput):
    u = member(req, "admin", "reception", write=True)
    with transaction() as c:
        item = c.execute(
            """SELECT b.id,b.status,s.price_cents FROM bookings b
               JOIN services s ON b.service_id=s.id WHERE b.id=?""",
            (booking_id,),
        ).fetchone()
        if not item:
            raise HTTPException(404, "Cita no encontrada")
        if item["status"] != "completed":
            raise HTTPException(409, "Primero debe completarse la cita")
        if item["price_cents"] <= 0:
            raise HTTPException(422, "El servicio no tiene un importe positivo")
        payment_id = uuid4().hex
        try:
            c.execute("INSERT INTO payments(id,booking_id,amount_cents,method,created_by,created_at) VALUES(?,?,?,?,?,?)",
                      (payment_id, booking_id, item["price_cents"], body.method, u["id"], stamp()))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Esta cita ya fue cobrada")
        audit(c, u["id"], "charged", "payment", payment_id)
    return private({"payment_id": payment_id, "amount_cents": item["price_cents"]}, 201)

@app.get("/api/report")
def report(req: Request, from_day: date, to_day: date):
    member(req, "admin", "reception")
    if to_day < from_day or (to_day - from_day).days > 366:
        raise HTTPException(422, "Rango inválido (máximo 366 días)")
    with connect() as c:
        result = c.execute(
            """SELECT COUNT(*) AS payments,COALESCE(SUM(p.amount_cents),0) AS gross_cents
               FROM payments p JOIN bookings b ON b.id=p.booking_id
               WHERE b.day BETWEEN ? AND ?""",
            (from_day.isoformat(), to_day.isoformat()),
        ).fetchone()
        appointments = c.execute(
            "SELECT COUNT(*) FROM bookings WHERE day BETWEEN ? AND ?",
            (from_day.isoformat(), to_day.isoformat()),
        ).fetchone()[0]
    return private({"payments": result["payments"], "gross_cents": result["gross_cents"],
                    "appointments": appointments, "currency": "MXN"})

def bootstrap(username: str, name: str, password: str):
    initialize()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{3,40}", username):
        raise ValueError("Usuario inválido")
    with transaction() as c:
        if c.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
            raise ValueError("Ya existe un administrador; no se puede volver a ejecutar bootstrap")
        identity = uuid4().hex
        c.execute("INSERT INTO users(id,username,name,role,password_hash,active,created_at) VALUES(?,?,?,?,?,1,?)",
                  (identity, username.lower(), name.strip(), "admin", hash_password(password), stamp()))
        audit(c, identity, "bootstrap", "staff", identity)
    return identity

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Crear el primer administrador local de FlowPass Clínicas")
    parser.add_argument("command", choices=["init-admin"])
    parser.add_argument("--username", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    from getpass import getpass
    password = getpass("Nueva contraseña (mínimo 12 caracteres): ")
    verify = getpass("Repetir contraseña: ")
    if password != verify:
        raise SystemExit("Las contraseñas no coinciden")
    print("Administrador creado:", bootstrap(args.username, args.name, password))
