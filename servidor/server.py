"""Mesa Lista v0.10: piloto y candidato comercial con datos persistentes."""
from __future__ import annotations
import io, os, re, json, time, hmac, hashlib, secrets, base64, sqlite3, threading, asyncio, zipfile
from collections import defaultdict, deque
from backup_manager import create_backup, inspect_archive
from menu_import_tools import parse_menu_import, MenuImportError, MAX_MENU_FILE_BYTES, key as menu_product_key
from menu_visual_import import (validate_visual_file, extract_visual_menu, normalize_extracted_rows,
                                vision_enabled, VisualMenuError, MAX_VISUAL_BYTES,
                                MAX_VISUAL_PAGES)
from reliability_core import order_request_fingerprint
from inventory_core import create_schema as create_inventory_schema, require_stock as settle_inventory, profitability as inventory_profitability
from restaurant_operations import schema as restaurant_schema, resolve_table, attach_restaurant
from finance_admin import schema as finance_schema, attach as attach_finance
from service_workflow import schema as service_schema, ROLE_SQL
from qr_settings_v52 import schema as qr_schema, attach as attach_qr_settings
from operational_print_v52 import attach as attach_operational_print
from operations import operating_mode, verify_production_config
from functools import lru_cache
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote, urlsplit
from uuid import uuid4
from fastapi import FastAPI, Request, HTTPException, Depends, File, Form, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, EmailStr, StrictInt
from PIL import Image, ImageOps, UnidentifiedImageError
Image.MAX_IMAGE_PIXELS = 20_000_000
import qrcode
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

BASE = Path(__file__).resolve().parent
DATA = Path(os.getenv('MESA_DATA_DIR', str(BASE/'data'))).resolve()
verify_production_config(DATA)
if operating_mode() == 'production':
    from security_controls import verify_public_launch_prerequisites
    verify_public_launch_prerequisites(os.environ)
WEB = BASE/'web'
DATA.mkdir(parents=True, exist_ok=True)
MEDIA = DATA/'uploads'; MEDIA.mkdir(exist_ok=True)
DB = DATA/'mesa_lista.sqlite3'; BACKUPS = DATA/'backups'; BACKUPS.mkdir(exist_ok=True)
TRACK_KEY_FILE=DATA/'tracking_secret.bin'
if not TRACK_KEY_FILE.exists():
    TRACK_KEY_FILE.write_bytes(secrets.token_bytes(32))
    try: TRACK_KEY_FILE.chmod(0o600)
    except OSError: pass
TRACK_KEY=TRACK_KEY_FILE.read_bytes()
PLATFORM_KEY = os.getenv('MESA_PLATFORM_KEY', '')
PUBLIC_BASE_URL = (os.getenv('MESA_PUBLIC_URL') or os.getenv('RENDER_EXTERNAL_URL') or '').rstrip('/')
BUSINESS_TIMEZONE=ZoneInfo(os.getenv('MESA_BUSINESS_TIMEZONE','America/Mexico_City'))
app = FastAPI(title='KiosTap + FlowPass — API', docs_url='/api/docs' if operating_mode() != 'production' else None, openapi_url='/openapi.json' if operating_mode() != 'production' else None)
app.mount('/uploads', StaticFiles(directory=str(MEDIA)), name='uploads')
from security_controls import apply_security_policy
from cookie_session import csrf_proof, issue as issue_session_cookies, revoke as revoke_session_cookies

@app.middleware('http')
async def secure_http_responses(req: Request, call_next):
    return await apply_security_policy(req, call_next, operating_mode() == 'production')

@app.middleware('http')
async def enforce_cookie_csrf(req:Request, call_next):
    path=req.url.path
    unsafe=req.method.upper() not in ('GET','HEAD','OPTIONS')
    public_api=(path.startswith('/api/public/') or path.startswith('/api/flowpass/public/'))
    exempt=path in ('/api/login','/api/register') or public_api
    legacy_api_client=(operating_mode() != 'production' and os.getenv('MESA_LEGACY_BEARER_AUTH','1')=='1'
                       and req.headers.get('Authorization','').startswith('Bearer ')
                       and req.headers.get('Authorization','').removeprefix('Bearer ').strip()!='cookie-session')
    if unsafe and path in ('/api/login','/api/register') and req.headers.get('Origin'):
        origin=urlsplit(req.headers['Origin'])
        if origin.scheme!=req.url.scheme or origin.netloc.lower()!=req.url.netloc.lower():
            return JSONResponse({'detail':'Origen de solicitud no permitido'},status_code=403)
    if unsafe and path.startswith('/api/') and not exempt and req.cookies.get('kt_session') and not legacy_api_client:
        session=req.cookies['kt_session']
        supplied=req.headers.get('X-CSRF-Token','')
        if not hmac.compare_digest(supplied,csrf_for_token(session)):
            return JSONResponse({'detail':'Se requiere protección CSRF; vuelve a iniciar sesión'},status_code=403,
                                headers={'Cache-Control':'no-store'})
        origin=req.headers.get('Origin','')
        if origin:
            url=urlsplit(origin)
            if url.scheme not in ('http','https') or url.netloc.lower()!=req.url.netloc.lower() or url.scheme!=req.url.scheme:
                return JSONResponse({'detail':'Origen de solicitud no permitido'},status_code=403)
    return await call_next(req)

_RATE = defaultdict(deque)
_RATE_LOCK = threading.Lock()
@app.middleware('http')
async def restrict_orders_addon(req: Request, call_next):
    """FlowPass-only businesses cannot reach the ordering APIs by bypassing the UI."""
    parts = req.url.path.split('/')
    # /api/businesses/{bid}/orders|products|shift|reports...
    if len(parts)>4 and parts[1:3]==['api','businesses'] and parts[4] in ('orders','products','shift','reports','reports.xlsx','inventory','profitability','tables','qr-settings','finance'):
        with connection() as con:
            row=con.execute('SELECT subscription FROM businesses WHERE id=?',(parts[3],)).fetchone()
        if row and row['subscription']=='flowpass_only':
            return JSONResponse({'detail':'Pedidos y caja no están contratados en este negocio'},status_code=403)
        with connection() as con:
            plan=con.execute('SELECT plan,status,paid_until FROM commercial_licenses WHERE business_id=?',(parts[3],)).fetchone() if con.execute("SELECT name FROM sqlite_master WHERE name='commercial_licenses'").fetchone() else None
        if not plan and os.getenv('MESA_PRODUCTION','0')=='1' and os.getenv('MESA_ALLOW_LEGACY_ORDERS','0')!='1':
            return JSONResponse({'detail':'Activa una licencia KiosTap antes de operar en producción'},status_code=403)
        if plan:
            from commercial_plans import PLANS
            from feature_access import paid_until_utc,utc_now
            end=paid_until_utc(plan['paid_until'])
            if plan['status']!='active' or not end or end<=utc_now() or not PLANS[plan['plan']]['orders']:
                return JSONResponse({'detail':'Activa o renueva tu plan KiosTap para usar pedidos'},status_code=403)
            if parts[4]=='reports.xlsx' and plan['plan'] not in ('kiostap_pro','combo_pro_negocio'):
                return JSONResponse({'detail':'Exportación avanzada disponible en KiosTap Pro'},status_code=403)
    # /api/public/{slug}/... is exclusively the public menu/order surface.
    if len(parts)>=4 and parts[1:3]==['api','public']:
        with connection() as con:
            row=con.execute('SELECT subscription FROM businesses WHERE slug=?',(parts[3],)).fetchone()
        if row and row['subscription']=='flowpass_only':
            return JSONResponse({'detail':'Este negocio no tiene pedidos KiosTap habilitados'},status_code=403)
        with connection() as con:
            plan=con.execute('''SELECT c.plan,c.status,c.paid_until FROM commercial_licenses c
                  JOIN businesses b ON b.id=c.business_id WHERE b.slug=?''',(parts[3],)).fetchone() if con.execute("SELECT name FROM sqlite_master WHERE name='commercial_licenses'").fetchone() else None
        if not plan and os.getenv('MESA_PRODUCTION','0')=='1' and os.getenv('MESA_ALLOW_LEGACY_ORDERS','0')!='1':
            return JSONResponse({'detail':'Activa una licencia KiosTap antes de operar en producción'},status_code=403)
        if plan:
            from commercial_plans import PLANS
            from feature_access import paid_until_utc,utc_now
            end=paid_until_utc(plan['paid_until'])
            if plan['status']!='active' or not end or end<=utc_now() or not PLANS[plan['plan']]['orders']:
                return JSONResponse({'detail':'El servicio KiosTap de este negocio no está activo'},status_code=403)
    return await call_next(req)

@app.middleware('http')
async def limit_abuse(req:Request,call_next):
    path=req.url.path
    is_queue_join = path.startswith('/api/flowpass/public/') and path.endswith('/join')
    is_public_booking = path.startswith('/api/flowpass/public/') and path.endswith('/booking/reservations')
    if req.method=='POST' and (path in ('/api/register','/api/login') or (path.startswith('/api/public/') and path.endswith('/orders')) or is_queue_join or is_public_booking or (path.startswith('/api/flowpass/businesses/') and path.endswith('/redeem-code'))):
        ip = req.client.host if req.client else 'unknown'
        limit,window = ((6,3600) if path=='/api/register' else (18,60) if path=='/api/login' else (12,60) if is_queue_join else (8,3600) if is_public_booking else (15,900) if path.endswith('/redeem-code') else (35,60))
        key = (ip,path.rsplit('/',2)[0] if '/public/' in path else path)
        with _RATE_LOCK:
            series=_RATE[key];current=time.time()
            while series and series[0]<current-window:series.popleft()
            if len(series)>=limit:
                return JSONResponse({'detail':'Demasiados intentos, inténtalo más tarde'}, status_code=429)
            series.append(current)
    return await call_next(req)


@contextmanager
def connection():
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON'); con.execute('PRAGMA busy_timeout=10000')
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback(); raise
    finally: con.close()

def setup():
    with connection() as con:
        con.execute('PRAGMA journal_mode=WAL')
        con.executescript('''
        CREATE TABLE IF NOT EXISTS businesses(id TEXT PRIMARY KEY, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL, color TEXT NOT NULL DEFAULT '#177b62', logo TEXT, active INTEGER NOT NULL DEFAULT 1, subscription TEXT NOT NULL DEFAULT 'trial', created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,display_name TEXT NOT NULL,password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, is_platform_admin INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS memberships(business_id TEXT NOT NULL,user_id TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('owner','cashier','kitchen')),active INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(business_id,user_id),FOREIGN KEY(business_id) REFERENCES businesses(id),FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS kiosk_staff_permissions(
            business_id TEXT NOT NULL,user_id TEXT NOT NULL,modules TEXT NOT NULL,
            updated_at TEXT NOT NULL,PRIMARY KEY(business_id,user_id),
            FOREIGN KEY(business_id,user_id) REFERENCES memberships(business_id,user_id));

        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,expires_at INTEGER NOT NULL,mfa_verified INTEGER NOT NULL DEFAULT 0,FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS legal_acceptances(
          id TEXT PRIMARY KEY,user_id TEXT NOT NULL,terms_version TEXT NOT NULL,
          privacy_version TEXT NOT NULL,recorded_at TEXT NOT NULL,source TEXT NOT NULL,
          FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE INDEX IF NOT EXISTS ix_legal_acceptance_user ON legal_acceptances(user_id,recorded_at);
        CREATE TABLE IF NOT EXISTS platform_mfa(user_id TEXT PRIMARY KEY,encrypted_secret TEXT NOT NULL,last_step INTEGER NOT NULL DEFAULT -1,created_at TEXT NOT NULL,FOREIGN KEY(user_id) REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,name TEXT NOT NULL,category TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',price_cents INTEGER NOT NULL,available INTEGER NOT NULL DEFAULT 1,extras TEXT NOT NULL DEFAULT '[]',photo TEXT,updated_at TEXT NOT NULL,FOREIGN KEY(business_id) REFERENCES businesses(id));
        CREATE INDEX IF NOT EXISTS ix_products_business ON products(business_id,category);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,folio INTEGER NOT NULL,business_day TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('pending','paid','ready','delivered','cancelled')),items TEXT NOT NULL,total_cents INTEGER NOT NULL,mode TEXT NOT NULL DEFAULT 'here',customer TEXT NOT NULL DEFAULT '',public_order INTEGER NOT NULL DEFAULT 0,device_hash TEXT,ip_hash TEXT, tracking_hash TEXT,client_key TEXT,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,paid_at TEXT,ready_at TEXT,delivered_at TEXT, UNIQUE(business_id,business_day,folio),UNIQUE(business_id,client_key),FOREIGN KEY(business_id) REFERENCES businesses(id));
        CREATE INDEX IF NOT EXISTS ix_orders_business ON orders(business_id,created_at);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,business_id TEXT NOT NULL,actor_id TEXT,order_id TEXT,action TEXT NOT NULL,details TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shifts(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,opened_by TEXT NOT NULL,opening_cents INTEGER NOT NULL,opened_at TEXT NOT NULL,closed_at TEXT,closing_cents INTEGER);
        CREATE TABLE IF NOT EXISTS cash_events(id TEXT PRIMARY KEY,shift_id TEXT NOT NULL,business_id TEXT NOT NULL,actor_id TEXT NOT NULL,kind TEXT NOT NULL,amount_cents INTEGER NOT NULL,note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,order_id TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS ix_one_open_shift ON shifts(business_id) WHERE closed_at IS NULL;
        CREATE TABLE IF NOT EXISTS cash_movement_requests(
          business_id TEXT NOT NULL,client_key TEXT NOT NULL,request_hash TEXT NOT NULL,
          event_id TEXT NOT NULL,PRIMARY KEY(business_id,client_key),
          FOREIGN KEY(event_id) REFERENCES cash_events(id));
        ''')
        # Imagen opcional por empresa. Migración aditiva: no toca ventas, usuarios o pedidos.
        if 'hero_image' not in {r['name'] for r in con.execute('PRAGMA table_info(businesses)')}:
            con.execute('ALTER TABLE businesses ADD COLUMN hero_image TEXT')
        # v0.40: retirar personal sin perder sus registros operativos.
        con.execute('''CREATE TABLE IF NOT EXISTS archived_staff(
          business_id TEXT NOT NULL,user_id TEXT NOT NULL,archived_at TEXT NOT NULL,
          PRIMARY KEY(business_id,user_id))''')
        if 'is_platform_admin' not in {r['name'] for r in con.execute('PRAGMA table_info(users)')}:
            con.execute('ALTER TABLE users ADD COLUMN is_platform_admin INTEGER NOT NULL DEFAULT 0')
        if 'mfa_verified' not in {r['name'] for r in con.execute('PRAGMA table_info(sessions)')}:
            con.execute('ALTER TABLE sessions ADD COLUMN mfa_verified INTEGER NOT NULL DEFAULT 0')
        # Ampliación no destructiva: conserva órdenes y pagos existentes.
        order_cols={r['name'] for r in con.execute('PRAGMA table_info(orders)')}
        if 'refunded_at' not in order_cols:
            con.execute('ALTER TABLE orders ADD COLUMN refunded_at TEXT')
        if 'refund_reason' not in order_cols:
            con.execute('ALTER TABLE orders ADD COLUMN refund_reason TEXT')
        # v0.45: fingerprint de la solicitud; NULL en pedidos históricos para no alterar ventas.
        if 'request_hash' not in order_cols:
            con.execute('ALTER TABLE orders ADD COLUMN request_hash TEXT')
        # Permite exactamente una devolución por pedido, aun con reintentos simultáneos.
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_one_refund_per_order ON cash_events(business_id,order_id) WHERE kind='refund'")
        create_inventory_schema(con)
        restaurant_schema(con)
        service_schema(con)
        finance_schema(con)
        qr_schema(con)
setup()

def now(): return datetime.now(timezone.utc).isoformat()
def tid(): return str(uuid4())
def fail(status, msg): raise HTTPException(status_code=status,detail=msg)
def digest(raw): return hashlib.sha256(raw.encode()).hexdigest()
def serialize(v): return {k:v[k] for k in v.keys()} if isinstance(v, sqlite3.Row) else dict(v)
def new_hash(password):
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(),salt=salt,n=2**14,r=8,p=1)
    return 'scrypt$'+base64.b64encode(salt).decode()+'$'+base64.b64encode(key).decode()
def check_hash(password,hashval):
    try:
        algo,salt,key=hashval.split('$')
        if algo!='scrypt': return False
        derived=hashlib.scrypt(password.encode(),salt=base64.b64decode(salt),n=2**14,r=8,p=1)
        return hmac.compare_digest(derived,base64.b64decode(key))
    except (ValueError, TypeError): return False

def session_token(req: Request):
    """Prefer the HttpOnly session cookie; legacy Bearer is pilot-only."""
    # Old API tooling in the local pilot may explicitly send a legacy Bearer.
    # Production rejects this path; first-party web clients never send it.
    if operating_mode() != 'production' and os.getenv('MESA_LEGACY_BEARER_AUTH','1') == '1':
        header = req.headers.get('Authorization','')
        if header.startswith('Bearer ') and header[7:].strip() not in ('','cookie-session'):
            return header[7:].strip()
    return req.cookies.get('kt_session','')

def csrf_for_token(token: str) -> str:
    return csrf_proof(token, TRACK_KEY)

def set_session_cookies(response: Response, request: Request, token: str):
    issue_session_cookies(response, request, token, TRACK_KEY, operating_mode() == 'production')

def clear_session_cookies(response: Response):
    revoke_session_cookies(response)

def require_login(req:Request):
    token = session_token(req)
    if len(token)<30: fail(401,'Inicia sesión')
    with connection() as con:
        u=con.execute('SELECT u.id,u.email,u.display_name,u.is_platform_admin,s.mfa_verified FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1',(digest(token),int(time.time()))).fetchone()
    if not u: fail(401,'La sesión caducó, vuelve a entrar')
    if u['is_platform_admin']:
        with connection() as con:
            configured=bool(con.execute('SELECT 1 FROM platform_mfa WHERE user_id=?',(u['id'],)).fetchone())
        if (configured or operating_mode()=='production') and not u['mfa_verified']:
            fail(401,'Vuelve a entrar con contraseña y código de autenticación')
    return {k:v for k,v in serialize(u).items() if k!='mfa_verified'}

# Secciones de la interfaz KiosTap: visibilidad separada de acciones con privilegios.
# Los perfiles antiguos conservan sus secciones actuales si no tienen asignación.
EMPLOYEE_SECTIONS=('dashboard','orders','catalog','cashier','kitchen','history','products','settings')
EMPLOYEE_DEFAULTS={'cashier':('catalog','cashier','history'),'kitchen':('kitchen',),'waiter':('orders','catalog','history')}
EMPLOYEE_PRODUCT_SECTIONS=frozenset(('dashboard','orders','catalog','cashier','kitchen','products'))
EMPLOYEE_ORDER_SECTIONS=frozenset(('dashboard','orders','cashier','kitchen','history'))
def validate_employee_sections(modules:list[str]):
    if any(type(item) is not str or item not in EMPLOYEE_SECTIONS for item in modules):
        fail(422,'Incluye solamente secciones autorizadas de KiosTap')
    if len(modules)!=len(set(modules)):fail(422,'No repitas secciones')
    return [key for key in EMPLOYEE_SECTIONS if key in modules]

def employee_sections(con,bid:str,uid:str,role:str):
    if role=='owner':return list(EMPLOYEE_SECTIONS)+['staff','audit']
    row=con.execute('SELECT modules FROM kiosk_staff_permissions WHERE business_id=? AND user_id=?',(bid,uid)).fetchone()
    if row is None:return list(EMPLOYEE_DEFAULTS.get(role,()))
    try:
        values=json.loads(row['modules'])
        if type(values) is not list:return []
        return [key for key in EMPLOYEE_SECTIONS if key in values]
    except (TypeError,ValueError):return []

def save_employee_sections(con,bid:str,uid:str,sections:list[str]):
    validated=validate_employee_sections(sections)
    con.execute('''INSERT INTO kiosk_staff_permissions(business_id,user_id,modules,updated_at)
      VALUES(?,?,?,?) ON CONFLICT(business_id,user_id)
      DO UPDATE SET modules=excluded.modules,updated_at=excluded.updated_at''',
      (bid,uid,json.dumps(validated),now()))
    return validated

def require_business(req:Request, business_id:str, roles=None):
    user=require_login(req)
    if user.get('is_platform_admin'):
        with connection() as con:
            b=con.execute('SELECT id,name,slug,active,subscription FROM businesses WHERE id=?',(business_id,)).fetchone()
        if not b:fail(404,'Negocio no encontrado')
        return user, {**serialize(b),'role':'owner'}
    with connection() as con:
        found=con.execute(f'''SELECT b.id,b.name,b.slug,b.active,b.subscription,{ROLE_SQL} AS role FROM memberships m JOIN businesses b ON b.id=m.business_id WHERE m.business_id=? AND m.user_id=? AND m.active=1''',(business_id,user['id'])).fetchone()
    if not found: fail(403,'No tienes permiso para entrar a este negocio')
    role=found['role']
    # New KiosTap seat table is independent from FlowPass; never grant access by
    # editing buttons or keeping a stale token after a downgrade.
    path=req.url.path
    segment=path.split('/')[4] if path.startswith('/api/businesses/'+business_id+'/') and len(path.split('/'))>4 else ''
    if role!='owner' and segment in ('products','orders','shift','reports','reports.xlsx','connections','audit','inventory','profitability','tables','qr-settings','finance'):
        with connection() as gate:
            if gate.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kiosk_staff_seats'").fetchone():
                license=gate.execute('SELECT plan FROM commercial_licenses WHERE business_id=?',(business_id,)).fetchone()
                if license:
                    assigned=gate.execute('SELECT enabled FROM kiosk_staff_seats WHERE business_id=? AND user_id=?',(business_id,user['id'])).fetchone()
                    if not assigned or not assigned['enabled']:
                        fail(403,'Tu lugar KiosTap está suspendido o no está asignado por el plan')
    if not found['active']: fail(403,'El negocio está suspendido; contacta a soporte')
    if role!='owner':
        with connection() as con:
            visible=set(employee_sections(con,business_id,user['id'],role))
        # La autorización de lectura ocurre en el servidor, no solo en el menú.
        if req.method=='GET':
            required=(
              EMPLOYEE_PRODUCT_SECTIONS if segment=='products' else
              EMPLOYEE_ORDER_SECTIONS if segment=='orders' else
              frozenset(('orders','cashier')) if segment=='tables' else
              frozenset(('cashier',)) if segment in ('shift','finance') else
              EMPLOYEE_ORDER_SECTIONS if segment=='connections' else None
            )
            if required is not None and not (visible & required):
                fail(403,'El dueño no te ha autorizado para consultar esta sección')
        if segment in ('shift','finance') and req.method!='GET' and 'cashier' not in visible:
            fail(403,'No tienes permiso para usar la caja')
    if roles and role not in roles: fail(403,'Este perfil no puede realizar esa acción')
    return user,serialize(found)

def public_business(slug):
    with connection() as con:
        b=con.execute('SELECT * FROM businesses WHERE slug=? AND active=1',(slug,)).fetchone()
    if not b: fail(404,'Establecimiento no encontrado o suspendido')
    return serialize(b)

def read_product(p):
    x=serialize(p);x['extras']=json.loads(x['extras']);x['available']=bool(x['available']);return x

def audit(con,bid,actor,action,details=None,oid=None):
    con.execute('INSERT INTO audit(business_id,actor_id,order_id,action,details,created_at) VALUES (?,?,?,?,?,?)',(bid,actor,oid,action,json.dumps(details or {},ensure_ascii=False),now()))

def expire_pending(con,bid):
    deadline=(datetime.now(timezone.utc)-timedelta(minutes=15)).isoformat()
    rows=con.execute("SELECT id FROM orders WHERE business_id=? AND status='pending' AND table_id IS NULL AND parent_order_id IS NULL AND kitchen_stage IS NULL AND settled_cents=0 AND COALESCE(qr_mode,'pay_first')='pay_first' AND created_at<?",(bid,deadline)).fetchall()
    for row in rows:
        con.execute("UPDATE orders SET status='cancelled',updated_at=? WHERE id=? AND status='pending'",(now(),row['id']))
        audit(con,bid,None,'auto_cancel',{'reason':'15 minutos sin pago'},row['id'])
    return len(rows)

def order_json(o,include_tracking=False):
    x=serialize(o);x['items']=json.loads(x['items']);x['public_order']=bool(x['public_order']);
    if x.get('refunded_at'):x['status']='refunded'
    if x.get('split_at'):x['status']='split'
    for key in ('tracking_hash','device_hash','ip_hash','client_key'):x.pop(key,None)
    if not include_tracking:x.pop('customer',None) if x['public_order'] else None
    return x

class Register(BaseModel):
    business_name:str=Field(min_length=2,max_length=100)
    slug:str=Field(pattern=r'^[a-z0-9][a-z0-9-]{2,50}$')
    name:str=Field(min_length=2,max_length=100)
    email:str=Field(min_length=6,max_length=254)
    password:str=Field(min_length=12,max_length=128)
    template:str=Field(default='blank',pattern='^(blank|cafe|tacos)$')
    accept_terms:bool=False
    acknowledge_privacy:bool=False
class Login(BaseModel):
    email:str
    password:str
    otp:str=Field(default='',max_length=6)
class ChangePassword(BaseModel):
    current_password:str=Field(min_length=1,max_length=128)
    new_password:str=Field(min_length=12,max_length=128)
class ResetStaffPassword(BaseModel):
    new_password:str=Field(min_length=12,max_length=128)
class ProductData(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    category:str=Field(min_length=1,max_length=60)
    description:str=Field(default='',max_length=200)
    price_cents:int=Field(ge=0,le=10000000)
    available:bool=True
    extras:list[dict]=Field(default_factory=list,max_length=15)
class BulkMenuItem(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    category:str=Field(min_length=1,max_length=60)
    description:str=Field(default='',max_length=200)
    price_cents:StrictInt=Field(ge=0,le=10000000)
    available:bool=True

class BulkMenuRequest(BaseModel):
    products:list[BulkMenuItem]=Field(min_length=1,max_length=200)

class OrderLine(BaseModel):
    product_id:str
    quantity:int=Field(ge=1,le=99)
    extra_ids:list[str]=Field(default_factory=list,max_length=8)
    note:str=Field(default='',max_length=200)
class OrderData(BaseModel):
    expected_total_cents:int|None=Field(default=None,ge=0,le=1000000000)
    table_id:str|None=Field(default=None,max_length=80)
    lines:list[OrderLine]=Field(min_length=1,max_length=30)
    customer:str=Field(default='',max_length=70)
    mode:str=Field(default='here',pattern='^(here|takeout)$')
    client_key:str=Field(min_length=12,max_length=80)
    payment_timing:str|None=Field(default=None,pattern='^(before|after)
    expected_revision:int|None=Field(default=None,ge=0)
    status:str=Field(pattern='^(paid|ready|delivered|cancelled)$')
    received_cents:int|None=Field(default=None,ge=0,le=100000000)
class FullCashRefund(BaseModel):
    reason:str=Field(min_length=8,max_length=200)
class StaffData(BaseModel):
    assign_flowpass:bool=False
    name:str=Field(min_length=2,max_length=100)
    email:str=Field(min_length=6,max_length=254)
    password:str=Field(min_length=12,max_length=128)
    role:str=Field(pattern='^(cashier|kitchen|waiter)$')
    modules:list[str]|None=Field(default=None,max_length=8)
class StaffModulesUpdate(BaseModel):
    modules:list[str]=Field(default_factory=list,max_length=8)
class BrandData(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    color:str=Field(pattern=r'^#[0-9a-fA-F]{6}$')
class PlatformUpdate(BaseModel): active:bool; subscription:str=Field(pattern='^(trial|active|past_due|cancelled|flowpass_only)$')

@app.post('/api/register',status_code=201)
def register(data:Register, response:Response, request:Request):
    # En producción el alta de negocios requiere un administrador o un flujo de invitación.
    if os.getenv('MESA_ENABLE_PUBLIC_REGISTRATION', '0' if operating_mode() == 'production' else '1') != '1':
        fail(403, 'El registro público está desactivado. Solicita una invitación.')
    if operating_mode() == 'production' and (not data.accept_terms or not data.acknowledge_privacy):
        fail(422,'Debes aceptar los términos y confirmar la lectura del aviso de privacidad')
    email=data.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):fail(400,'Correo inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone():fail(409,'Correo ya registrado')
        if con.execute('SELECT id FROM businesses WHERE slug=?',(data.slug,)).fetchone():fail(409,'Este enlace de negocio ya existe')
        user_id,bid=tid(),tid()
        con.execute('INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)',(user_id,email,data.name.strip(),new_hash(data.password)))
        con.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',(bid,data.slug,data.business_name.strip(),now()))
        con.execute("INSERT INTO memberships VALUES(?,?, 'owner', 1)",(bid,user_id))
        if data.accept_terms and data.acknowledge_privacy:
            con.execute('INSERT INTO legal_acceptances VALUES(?,?,?,?,?,?)',
              (tid(),user_id,TERMS_VERSION,PRIVACY_VERSION,now(),'business_registration'))
        templates={
            'cafe':[('Café americano','Bebidas',4500),('Cappuccino','Bebidas',6500),('Latte de vainilla','Bebidas',7500),('Croissant','Desayunos',6800),('Panqué de limón','Postres',4800)],
            'tacos':[('Taco al pastor','Tacos',2800),('Taco de bistec','Tacos',3500),('Quesadilla','Antojitos',5500),('Agua de horchata','Bebidas',3500),('Refresco','Bebidas',2800)]
        }
        for title,category,price in templates.get(data.template,[]):
            con.execute('INSERT INTO products(id,business_id,name,category,description,price_cents,available,extras,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                (tid(),bid,title,category,'Precio ilustrativo. Modifícalo antes de usar el menú.',price,1,'[]',now()))
        audit(con,bid,user_id,'business_created',{'template':data.template})
        token=secrets.token_urlsafe(36)
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at,mfa_verified) VALUES(?,?,?,0)',(digest(token),user_id,int(time.time())+12*3600))
    set_session_cookies(response,request,token)
    return {'token': ('cookie-session' if request.headers.get('X-KiosTap-Cookie-Auth') == '1' or operating_mode() == 'production' else token), 'business_id':bid}

@app.post('/api/login')
def login(data:Login, response:Response, request:Request):
    # Password + one-time TOTP. Authenticate in a write transaction so a TOTP
    # counter cannot be used twice by concurrent requests.
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        user=con.execute('SELECT * FROM users WHERE email=? AND active=1',(data.email.strip().lower(),)).fetchone()
        if not user or not check_hash(data.password,user['password_hash']):fail(401,'Credenciales incorrectas')
        verified=0
        if user['is_platform_admin']:
            row=con.execute('SELECT 1 FROM platform_mfa WHERE user_id=?',(user['id'],)).fetchone()
            if not row and operating_mode()=='production':
                fail(403,'MFA obligatorio: configura la cuenta desde Terminal antes de operar')
            if row:
                from admin_mfa import encryption_key,validate_and_consume
                key=encryption_key(TRACK_KEY,operating_mode()=='production')
                if not validate_and_consume(con,user['id'],data.otp,key):
                    fail(401,'Credenciales o código de autenticación incorrectos')
                verified=1
        token=secrets.token_urlsafe(36)
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at,mfa_verified) VALUES(?,?,?,?)',
                    (digest(token),user['id'],int(time.time())+12*3600,verified))
        con.execute('DELETE FROM sessions WHERE expires_at<?',(int(time.time()),))
    set_session_cookies(response,request,token)
    return {'token': ('cookie-session' if request.headers.get('X-KiosTap-Cookie-Auth') == '1' or operating_mode() == 'production' else token)}

@app.post('/api/logout')
def logout(req:Request, response:Response):
    u=require_login(req)
    token=session_token(req)
    with connection() as con:
        con.execute('DELETE FROM sessions WHERE user_id=? AND token_hash=?',(u['id'],digest(token)))
    clear_session_cookies(response)
    return {'ok':True}

@app.post('/api/account/change-password')
def change_own_password(req:Request,data:ChangePassword):
    u=require_login(req)
    with connection() as con:
        row=con.execute('SELECT password_hash FROM users WHERE id=?',(u['id'],)).fetchone()
        if not row or not check_hash(data.current_password,row['password_hash']):fail(403,'Contraseña actual incorrecta')
        con.execute('UPDATE users SET password_hash=? WHERE id=?',(new_hash(data.new_password),u['id']))
        token=session_token(req)
        con.execute('DELETE FROM sessions WHERE user_id=? AND token_hash!=?',(u['id'],digest(token)))
    return {'ok':True}

TERMS_VERSION = '2026-10-draft-01'
PRIVACY_VERSION = '2026-10-draft-01'
class LegalAcceptance(BaseModel):
    accept_terms:bool
    acknowledge_privacy:bool

@app.get('/api/legal/status')
def legal_status(req:Request):
    user=require_login(req)
    with connection() as con:
        last=con.execute('SELECT terms_version,privacy_version,recorded_at FROM legal_acceptances WHERE user_id=? ORDER BY recorded_at DESC LIMIT 1',(user['id'],)).fetchone()
    return {'terms_version':TERMS_VERSION,'privacy_version':PRIVACY_VERSION,
            'accepted':bool(last and last['terms_version']==TERMS_VERSION and last['privacy_version']==PRIVACY_VERSION),
            'recorded_at':last['recorded_at'] if last else None}

@app.post('/api/legal/accept')
def legal_accept(req:Request,data:LegalAcceptance):
    user=require_login(req)
    if not data.accept_terms or not data.acknowledge_privacy:
        fail(422,'Se requiere confirmación expresa')
    with connection() as con:
        con.execute('INSERT INTO legal_acceptances VALUES(?,?,?,?,?,?)',
            (tid(),user['id'],TERMS_VERSION,PRIVACY_VERSION,now(),'authenticated_account'))
    return {'ok':True,'terms_version':TERMS_VERSION,'privacy_version':PRIVACY_VERSION}

@app.get('/api/me')
def me(req:Request):
    user=require_login(req)
    with connection() as con:
        if user.get('is_platform_admin'):
            rows=con.execute("SELECT id,slug,name,color,logo,hero_image,'owner' AS role FROM businesses ORDER BY name").fetchall()
        else:
            rows=con.execute(f'SELECT b.id,b.slug,b.name,b.color,b.logo,b.hero_image,{ROLE_SQL} AS role FROM memberships m JOIN businesses b ON b.id=m.business_id WHERE m.user_id=? AND m.active=1 AND b.active=1 ORDER BY b.name',(user['id'],)).fetchall()
    return {'user':user,'businesses':[serialize(r) for r in rows]}

@app.get('/api/businesses/{bid}/modules')
def business_modules(bid: str, req: Request):
    """Read-only central module status for onboarding; not a security substitute."""
    user,member=require_business(req, bid)
    with connection() as con:
        nav=employee_sections(con,bid,user['id'],member['role'])
        if user.get('is_platform_admin'):nav.append('platform')
        if member['role']!='owner':
            commercial_seat=con.execute('SELECT 1 FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone()
            if commercial_seat:
                seat=con.execute('SELECT enabled FROM kiosk_staff_seats WHERE business_id=? AND user_id=?',(bid,user['id'])).fetchone()
                if not seat or not seat['enabled']:nav=[]
        b = con.execute('SELECT active, subscription FROM businesses WHERE id=?',(bid,)).fetchone()
        ent = con.execute("SELECT status,paid_until FROM feature_entitlements WHERE business_id=? AND feature='flowpass'",(bid,)).fetchone()
    from feature_access import licensed
    orders_ok = bool(b['active']) and b['subscription'] not in ('flowpass_only','past_due','cancelled')
    if os.getenv('MESA_PRODUCTION','0')=='1' and os.getenv('MESA_ALLOW_LEGACY_ORDERS','0')!='1':
        orders_ok=False
    flow_ok = licensed(ent['status'] if ent else None,ent['paid_until'] if ent else None,bool(b['active']))
    status = ('active' if flow_ok else 'suspended' if not b['active'] else
              'revoked' if ent and ent['status']=='revoked' else
              'expired' if ent and ent['status']=='active' else 'not_subscribed')
    plan=read_commercial_plan(bid)
    if plan['plan'] is not None:
        orders_ok=plan['orders'];flow_ok=plan['flowpass'];status=plan['status']
        return {'business_id':bid,'orders':{'enabled':orders_ok,'subscription':plan['plan']},
                'flowpass':{'enabled':flow_ok,'status':status,'paid_until':plan['paid_until'],
                            'tier':plan['flowpass_tier'],'employee_limit':plan['employee_limit']},
                'plan':plan,'can_redeem':True,'navigation':nav}
    return {'business_id':bid,'orders':{'enabled':orders_ok,'subscription':b['subscription']},
            'flowpass':{'enabled':flow_ok,'status':status,'paid_until':ent['paid_until'] if ent else None},
            'can_redeem':True,'navigation':nav}


_MENU_VISION_RECENT = defaultdict(deque)
_MENU_VISION_LOCK = threading.Lock()

@app.get('/api/businesses/{bid}/products/visual-capabilities')
def visual_menu_capabilities(req:Request,bid:str):
    require_business(req,bid,('owner',))
    return {'visual_enabled':vision_enabled(),
            'pdf_text_enabled':True,'max_pages':MAX_VISUAL_PAGES,
            'max_size_mb':6,'requires_consent':True}

@app.post('/api/businesses/{bid}/products/visual-preview')
async def menu_visual_preview(req:Request,bid:str,
                              file:UploadFile=File(...),
                              consent:bool=Form(default=False)):
    """Analyze only; owner reviews and edits before explicit bulk import."""
    actor,_=require_business(req,bid,('owner',))
    if not consent:fail(422,'Confirma el aviso de privacidad antes de analizar el archivo')
    raw=await file.read(MAX_VISUAL_BYTES+1)
    if len(raw)>MAX_VISUAL_BYTES:fail(413,'La foto o PDF supera 6 MB')
    try:
        checked=await asyncio.wait_for(asyncio.to_thread(
            validate_visual_file,file.filename or '',raw),timeout=20)
    except VisualMenuError as exc:
        fail(exc.status,str(exc))
    except asyncio.TimeoutError:
        fail(408,'El archivo tardó demasiado en procesarse')
    # Bound potential third-party charges and reject repeated button taps.
    now_tick=time.monotonic()
    with _MENU_VISION_LOCK:
        attempts=_MENU_VISION_RECENT[(actor['id'],bid)]
        while attempts and attempts[0]<now_tick-600:
            attempts.popleft()
        if len(attempts)>=4:
            fail(429,'Máximo cuatro análisis en diez minutos; inténtalo más tarde')
        attempts.append(now_tick)
    try:
        extracted,engine=await asyncio.wait_for(asyncio.to_thread(
            extract_visual_menu,checked),timeout=55)
    except VisualMenuError as exc:
        fail(exc.status,str(exc))
    except asyncio.TimeoutError:
        fail(504,'El análisis visual tardó demasiado; intenta con una imagen más pequeña')
    except Exception:
        fail(502,'No se pudo completar el reconocimiento del menú')
    with connection() as con:
        existing={(menu_product_key(row['name']),menu_product_key(row['category']))
                  for row in con.execute('SELECT name,category FROM products WHERE business_id=?',(bid,))}
    try:
        preview=normalize_extracted_rows(extracted,existing)
    except VisualMenuError as exc:
        fail(exc.status,str(exc))
    return {**preview,'engine':engine,'external_ai_used':engine=='ai_vision',
            'saved':False}

@app.post('/api/businesses/{bid}/products/import-preview')
async def menu_import_preview(req:Request,bid:str,
                              file:UploadFile|None=File(default=None),
                              text:str=Form(default='',max_length=60000)):
    """Read-only preview. Explicit confirmation is REQUIRED before any insertion."""
    require_business(req,bid,('owner',))
    if file and file.filename:
        content=await file.read(MAX_MENU_FILE_BYTES+1)
        try:
            parsed,errors=parse_menu_import(filename=file.filename,raw=content,pasted_text=text)
        except MenuImportError as exc:
            fail(400,str(exc))
    else:
        try:
            parsed,errors=parse_menu_import(pasted_text=text)
        except MenuImportError as exc:
            fail(400,str(exc))
    with connection() as con:
        existing={(menu_product_key(row['name']),menu_product_key(row['category']))
                  for row in con.execute('SELECT name,category FROM products WHERE business_id=?',(bid,))}
    seen=set()
    ready,rows=[],[]
    for item in parsed:
        identity=(menu_product_key(item['name']),menu_product_key(item['category']))
        duplicate=identity in existing or identity in seen
        if duplicate:
            state='duplicate';reason='Ya existe en el negocio o se repite en el archivo'
        else:
            state='ready';reason=''
            ready.append({k:v for k,v in item.items() if k!='line'})
        seen.add(identity)
        rows.append({**item,'status':state,'message':reason})
    rows.extend({'line':e['line'],'name':e['name'],'status':'error','message':e['message']} for e in errors)
    rows.sort(key=lambda row: row['line'])
    return {'rows':rows,'products':ready,'ready_count':len(ready),
            'duplicate_count':sum(row['status']=='duplicate' for row in rows),
            'error_count':len(errors),'total':len(rows),
            'limit':200}

@app.post('/api/businesses/{bid}/products/import',status_code=201)
def menu_import_commit(req:Request,bid:str,data:BulkMenuRequest):
    """Atomic per-business insert. Existing products are never overwritten."""
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        existing={(menu_product_key(row['name']),menu_product_key(row['category']))
                  for row in con.execute('SELECT name,category FROM products WHERE business_id=?',(bid,))}
        added,skipped=[],0
        for item in data.products:
            name=item.name.strip();category=item.category.strip()
            if not name or not category:fail(422,'Nombre y categoría obligatorios')
            identity=(menu_product_key(name),menu_product_key(category))
            if identity in existing:
                skipped+=1
                continue
            pid=tid()
            con.execute('INSERT INTO products(id,business_id,name,category,description,price_cents,available,extras,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                        (pid,bid,name,category,item.description.strip(),item.price_cents,int(item.available),'[]',now()))
            existing.add(identity)
            added.append({'id':pid,'name':name})
        audit(con,bid,actor['id'],'menu_bulk_import',
              {'created':len(added),'skipped_duplicate':skipped,'submitted':len(data.products)})
    return {'created':len(added),'skipped_duplicate':skipped,'submitted':len(data.products)}

@app.get('/api/businesses/{bid}/products')
def products(req:Request,bid:str):
    require_business(req,bid)
    with connection() as con:
        rows=con.execute('SELECT * FROM products WHERE business_id=? ORDER BY category,name',(bid,)).fetchall()
    return {'products':[read_product(p) for p in rows]}

@app.post('/api/businesses/{bid}/products',status_code=201)
def save_product(req:Request,bid:str,data:ProductData):
    actor,_=require_business(req,bid,('owner',))
    cleaned=[]
    for e in data.extras:
        title=str(e.get('name','')).strip()[:80];price=e.get('price_cents',0)
        if not title or type(price)!=int or not 0<=price<=500000: fail(400,'Extra inválido')
        cleaned.append({'id':tid(),'name':title,'price_cents':price})
    pid=tid()
    with connection() as con:
        con.execute('INSERT INTO products(id,business_id,name,category,description,price_cents,available,extras,updated_at) VALUES (?,?,?,?,?,?,?,?,?)',
            (pid,bid,data.name.strip(),data.category.strip(),data.description.strip(),data.price_cents,int(data.available),json.dumps(cleaned),now()))
        audit(con,bid,actor['id'],'product_created',{'product_id':pid,'name':data.name,'price_cents':data.price_cents})
    return {'id':pid}

@app.put('/api/businesses/{bid}/products/{pid}')
def edit_product(req:Request,bid:str,pid:str,data:ProductData):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        old=con.execute('SELECT * FROM products WHERE id=? AND business_id=?',(pid,bid)).fetchone()
        if not old:fail(404,'Producto inexistente')
        extras=[]
        for e in data.extras:
            title=str(e.get('name','')).strip()[:80];price=e.get('price_cents',0)
            if not title or type(price)!=int or not 0<=price<=500000:fail(400,'Extra inválido')
            extra_id=str(e.get('id') or tid())
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',extra_id):fail(422,'Identificador de extra inválido')
            if any(x['id']==extra_id for x in extras):fail(422,'Identificador de extra duplicado')
            extras.append({'id':extra_id, 'name':title,'price_cents':price})
        con.execute('UPDATE products SET name=?,category=?,description=?,price_cents=?,available=?,extras=?,updated_at=? WHERE id=? AND business_id=?',
            (data.name.strip(),data.category.strip(),data.description.strip(),data.price_cents,int(data.available),json.dumps(extras),now(),pid,bid))
        audit(con,bid,actor['id'],'product_updated',{'product_id':pid,'old_price_cents':old['price_cents'],'new_price_cents':data.price_cents})
    return {'ok':True}

@app.post('/api/businesses/{bid}/products/{pid}/photo')
async def upload_photo(req:Request,bid:str,pid:str,file:UploadFile=File(...)):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        if not con.execute('SELECT 1 FROM products WHERE business_id=? AND id=?',(bid,pid)).fetchone():fail(404,'Producto inexistente')
    data=await file.read(3*1024*1024+1)
    if len(data)>3*1024*1024:fail(413,'La imagen supera 3 MB')
    try:
        im=Image.open(io.BytesIO(data));im.verify()
        im=Image.open(io.BytesIO(data));
        if im.format not in ('PNG','JPEG','WEBP'):fail(400,'Imagen no permitida')
        im.thumbnail((900,900))
        if im.mode not in ('RGB','RGBA'):im=im.convert('RGB')
        dest=MEDIA/bid;dest.mkdir(parents=True,exist_ok=True)
        filename=tid()+'.webp'
        im.save(dest/filename,'WEBP',quality=82,method=5)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):fail(400,'Imagen inválida')
    uri='/uploads/'+bid+'/'+filename
    with connection() as con:
        con.execute('UPDATE products SET photo=?,updated_at=? WHERE business_id=? AND id=?',(uri,now(),bid,pid))
        audit(con,bid,actor['id'],'photo_updated',{'product_id':pid})
    return {'url':uri}

def snapshot_lines(con,bid,lines):
    items=[];total=0
    for line in lines:
        product=con.execute('SELECT * FROM products WHERE id=? AND business_id=? AND available=1',(line.product_id,bid)).fetchone()
        if not product:fail(400,'Hay un producto agotado o ajeno al negocio')
        extras=json.loads(product['extras'])
        selected=[]
        if len(set(line.extra_ids))!=len(line.extra_ids):fail(400,'Extra duplicado')
        for exid in line.extra_ids:
            extra=next((e for e in extras if e['id']==exid),None)
            if not extra:fail(400,'Extra no disponible')
            selected.append({'id':extra['id'],'name':extra['name'],'price_cents':extra['price_cents']})
        unit=product['price_cents']+sum(e['price_cents'] for e in selected)
        sub=unit*line.quantity
        if sub>100000000 or total+sub>100000000:fail(400,'Pedido supera el límite permitido')
        total+=sub
        items.append({'name':product['name'],'product_id':product['id'],'photo':product['photo'],
                      'price_cents':product['price_cents'],'quantity':line.quantity,
                      'extras':selected,'note':line.note,'subtotal_cents':sub})
    return items,total

def websocket_authorized(token,bid):
    """Revalidar acceso también después de un cambio de clave o suspensión."""
    with connection() as con:
        member=con.execute("""SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id JOIN businesses b ON b.id=?
          WHERE s.token_hash=? AND s.expires_at>? AND u.active=1 AND b.subscription!='flowpass_only'
          AND (u.is_platform_admin=1 OR (b.active=1 AND EXISTS
          (SELECT 1 FROM memberships m WHERE m.user_id=u.id AND m.business_id=b.id AND m.active=1
            AND (m.role='owner' OR NOT EXISTS (SELECT 1 FROM commercial_licenses cl WHERE cl.business_id=b.id)
                 OR EXISTS (SELECT 1 FROM kiosk_staff_seats k WHERE k.business_id=b.id AND k.user_id=u.id AND k.enabled=1)))))""",
          (bid,digest(token),int(time.time()))).fetchone()
    if member:
        with connection() as con:
            current=con.execute(f'''SELECT u.id,u.is_platform_admin,{ROLE_SQL} AS role FROM sessions s
              JOIN users u ON u.id=s.user_id
              LEFT JOIN memberships m ON m.business_id=? AND m.user_id=u.id AND m.active=1
              WHERE s.token_hash=?''',(bid,digest(token))).fetchone()
            if current and not current['is_platform_admin'] and current['role']!='owner':
                if not (set(employee_sections(con,bid,current['id'],current['role'])) & EMPLOYEE_ORDER_SECTIONS):
                    return False
        with connection() as con:
            admin=con.execute('''SELECT u.id,s.mfa_verified FROM sessions s JOIN users u ON u.id=s.user_id
               WHERE s.token_hash=? AND u.is_platform_admin=1''',(digest(token),)).fetchone()
            if admin:
                has_mfa=con.execute('SELECT 1 FROM platform_mfa WHERE user_id=?',(admin['id'],)).fetchone()
                if (has_mfa or operating_mode()=='production') and not admin['mfa_verified']:
                    return False
            row=con.execute('SELECT plan,status,paid_until FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone() if con.execute("SELECT name FROM sqlite_master WHERE name='commercial_licenses'").fetchone() else None
        if not row and os.getenv('MESA_PRODUCTION','0')=='1' and os.getenv('MESA_ALLOW_LEGACY_ORDERS','0')!='1':
            return False
        if row:
            from commercial_plans import PLANS
            from feature_access import paid_until_utc,utc_now
            expire=paid_until_utc(row['paid_until'])
            return bool(row['status']=='active' and expire and expire>utc_now() and PLANS[row['plan']]['orders'])
    return bool(member)

async def send_live(bid,event,payload=None):
    data=json.dumps({'type':event,'business_id':bid,'payload':payload or {},'ts':now()})
    for ws in list(app.state.ws_connections.get(bid,set())):
        token=app.state.ws_tokens.get(ws)
        if not token or not websocket_authorized(token,bid):
            app.state.ws_connections[bid].discard(ws)
            app.state.ws_tokens.pop(ws,None)
            try:await ws.close(code=1008)
            except Exception:pass
            continue
        try:await ws.send_text(data)
        except Exception:app.state.ws_connections[bid].discard(ws)

async def create_order(bid,data,public=False,device_hash=None,ip_hash=None, actor_id=None):
    token=hmac.new(TRACK_KEY, (bid+":"+data.client_key).encode(), hashlib.sha256).hexdigest() if public else None
    request_hash=order_request_fingerprint(data, TRACK_KEY)
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        expire_pending(con,bid)
        old=con.execute('SELECT * FROM orders WHERE business_id=? AND client_key=?',(bid,data.client_key)).fetchone()
        if old:
            if public and old['device_hash'] != device_hash:
                fail(409,'Pedido repetido desde otro dispositivo')
            # Las claves solo permiten reintentos del MISMO contenido. No aceptar cambios
            # silenciosamente: para modificar un pedido se requiere otro flujo autorizado.
            # Pedidos anteriores a v0.45 no poseen huella: preservar su comportamiento
            # histórico sin sobrescribirlos ni intentar reconstruir datos ya modificados.
            if old['request_hash'] is not None and not hmac.compare_digest(old['request_hash'],request_hash):
                fail(409,'Esta clave ya corresponde a otro pedido. Revisa el pedido existente antes de enviar uno nuevo.')
            if public:
                return {'order':order_json(old),'tracking_token':token}
            return {'order':order_json(old)}
        if public:
            cap=con.execute("SELECT COUNT(*) FROM orders WHERE business_id=? AND public_order=1 AND device_hash=? AND status='pending'",(bid,device_hash)).fetchone()[0]
            ipcap=con.execute("SELECT COUNT(*) FROM orders WHERE business_id=? AND public_order=1 AND ip_hash=? AND status='pending'",(bid,ip_hash)).fetchone()[0]
            if cap>=3 or ipcap>=20:fail(429,'Hay demasiados pedidos sin pagar desde este dispositivo o red')
        table=resolve_table(con,bid,data.table_id,data.mode)
        qr_mode='pay_first'
        if public:
            preference=con.execute('SELECT payment_mode FROM kt_finance_settings WHERE business_id=?',(bid,)).fetchone()
            if preference:
                mode=preference['payment_mode']
                if data.payment_timing is not None and mode!='flexible' and data.payment_timing!=mode:
                    # For takeout, configured 'after' always falls back to prepayment.
                    if not (mode=='after' and (not table or data.mode!='here') and data.payment_timing=='before'):
                        fail(422,'La forma de pago cambió; actualiza el menú')
                if mode=='flexible':
                    if data.payment_timing is None:
                        fail(422,'Elige cuándo pagar y confirma de nuevo')
                    chosen=data.payment_timing
                else:
                    chosen=mode
                if not table or data.mode!='here':
                    if data.payment_timing=='after':
                        fail(422,'Pagar después solo está disponible para mesas identificadas')
                    chosen='before'
                qr_mode='staff_approval' if chosen=='after' else 'pay_first'
            else:
                # Unconfigured businesses keep their existing QR mode unchanged.
                settings=con.execute('SELECT qr_mode FROM businesses WHERE id=?',(bid,)).fetchone()
                if table and data.mode=='here' and settings and settings['qr_mode']=='staff_approval':
                    qr_mode='staff_approval'
                if data.payment_timing is not None and data.payment_timing!=('after' if qr_mode=='staff_approval' else 'before'):
                    fail(422,'La configuración de pago cambió; actualiza el menú')
        items,total=snapshot_lines(con,bid,data.lines)
        if data.expected_total_cents is not None and data.expected_total_cents!=total:
            fail(422,'Los precios cambiaron. Actualiza los precios del carrito y revisa el total antes de enviar.')
        business_day=datetime.now(BUSINESS_TIMEZONE).strftime('%Y-%m-%d')
        folio=con.execute('SELECT COALESCE(MAX(folio),0)+1 FROM orders WHERE business_id=? AND business_day=?',(bid,business_day)).fetchone()[0]
        oid=tid();ts=now()
        con.execute('INSERT INTO orders(id,business_id,folio,business_day,status,items,total_cents,mode,customer,public_order,device_hash,ip_hash,tracking_hash,client_key,created_at,updated_at,request_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (oid,bid,folio,business_day,'pending',json.dumps(items,ensure_ascii=False),total,data.mode,data.customer.strip(),int(public),device_hash,ip_hash,digest(token) if token else None,data.client_key,ts,ts,request_hash))
        con.execute('UPDATE orders SET table_id=?,table_name=?,qr_mode=? WHERE id=?',(table['id'] if table else None,table['name'] if table else None,qr_mode,oid))
        audit(con,bid,None if public else actor_id,'order_created',{'public':public,'total_cents':total,'qr_mode':qr_mode},oid)
        order=order_json(con.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
    await send_live(bid,'order_created',{'id':oid,'folio':folio,'status':'pending'})
    return {'order':order, 'tracking_token':token} if public else {'order':order}

@app.get('/api/businesses/{bid}/connections')
def connections(req:Request,bid:str):
    # Solo el personal autorizado de ESTE establecimiento puede consultar cuántas
    # pantallas están conectadas. No se exponen identidades ni tokens.
    require_business(req,bid)
    return {'business_id':bid,'online':len(app.state.ws_connections.get(bid,set()))}

@app.get('/api/businesses/{bid}/orders')
def get_orders(req:Request,bid:str):
    require_business(req,bid)
    with connection() as con:
        con.execute('BEGIN IMMEDIATE');expire_pending(con,bid)
        # Keep the recent history window AND every unfinished, non-refunded order.
        # Otherwise an older paid order disappears from kitchen after 250 new orders.
        rows=con.execute('''SELECT * FROM orders WHERE business_id=? AND (
          (status IN ('pending','paid','ready') AND refunded_at IS NULL AND split_at IS NULL)
          OR id IN (SELECT id FROM orders WHERE business_id=? ORDER BY created_at DESC,id DESC LIMIT 250)
        ) ORDER BY created_at DESC,id DESC''',(bid,bid)).fetchall()
    return {'orders':[order_json(o) for o in rows]}

@app.post('/api/businesses/{bid}/orders')
async def staff_order(req:Request,bid:str,data:OrderData):
    user,member=require_business(req,bid,('owner','waiter'))
    if member['role']=='waiter':
        with connection() as con:
            if 'orders' not in employee_sections(con,bid,user['id'],member['role']):fail(403,'No tienes permiso para tomar pedidos')
    return await create_order(bid,data,actor_id=user['id'])

@app.get('/api/businesses/{bid}/orders/by-client-key/{client_key}')
def locate_order(req:Request,bid:str,client_key:str):
    # Para resolver envíos inciertos, no para buscar datos de otro establecimiento.
    require_business(req,bid,('owner','waiter'))
    if not 12 <= len(client_key) <= 80:fail(400,'Clave de pedido inválida')
    with connection() as con:
        row=con.execute('SELECT * FROM orders WHERE business_id=? AND client_key=? AND public_order=0',(bid,client_key)).fetchone()
    return {'found':bool(row),'order':order_json(row) if row else None}

@app.post('/api/businesses/{bid}/orders/{oid}/status')
async def change_status(req:Request,bid:str,oid:str,data:ChangeStatus):
    actor,member=require_business(req,bid)
    if member['role']!='owner':
        with connection() as con:
            visible=employee_sections(con,bid,actor['id'],member['role'])
        needed='cashier' if data.status=='paid' else 'kitchen' if data.status in ('ready','delivered') else None
        if needed and needed not in visible:fail(403,'El dueño no te ha autorizado para esta operación')
    # Los cobros ya asentados no pueden anularse sin registrar una devolución.
    # En esta candidata aún no existe flujo de devolución: bloquear el cambio
    # impide que el reporte deje de contar la venta mientras Caja conserva el ingreso.
    allowed={'pending':{'paid':['owner','cashier'],'cancelled':['owner']},
             'paid':{'ready':['owner','kitchen']},
             'ready':{'delivered':['owner','kitchen']}}
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        order=con.execute('SELECT * FROM orders WHERE business_id=? AND id=?',(bid,oid)).fetchone()
        if not order:fail(404,'Pedido no encontrado')
        if order['service_managed']:fail(409,'Continúa este pedido desde Servicio y cobros')
        if data.expected_revision is not None and order['revision']!=data.expected_revision:fail(409,'El pedido cambió. Actualiza antes de cobrar o cambiar su estado')
        if order['refunded_at']:fail(409,'Este pedido ya fue devuelto')
        if member['role'] not in allowed.get(order['status'],{}).get(data.status,[]):fail(409,'Cambio no permitido o sin permisos')
        if data.status=='paid' and data.received_cents is None:
            fail(400,'Para registrar un cobro en efectivo debes indicar el importe recibido')
        if data.status=='paid' and data.received_cents<order['total_cents']:
            fail(400,'Dinero recibido insuficiente')
        if data.status=='paid' and not con.execute('SELECT 1 FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone():fail(409,'Debes abrir turno de caja antes de cobrar')
        ts=now();column={'paid':'paid_at','ready':'ready_at','delivered':'delivered_at'}.get(data.status)
        con.execute('UPDATE orders SET status=?,updated_at=?,revision=revision+1'+((','+column+'=?') if column else '')+' WHERE id=? AND business_id=?',
                    ((data.status,ts,ts,oid,bid) if column else (data.status,ts,oid,bid)))
        if data.status=='paid':
            # Atomic with changing order status and cash ledger; no partial payments/stock.
            try: settle_inventory(con,bid,oid,json.loads(order['items']),actor['id'],ts)
            except ValueError as exc:fail(409,str(exc))
            shift=con.execute('SELECT id FROM shifts WHERE business_id=? AND closed_at IS NULL ORDER BY opened_at DESC LIMIT 1',(bid,)).fetchone()
            # Solo queda una venta en Caja por pedido y transición válida.
            con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',
                        (tid(),shift['id'],bid,actor['id'],'sale',order['total_cents'],
                         json.dumps({'received':data.received_cents,'change':data.received_cents-order['total_cents']}),ts,oid))
        audit(con,bid,actor['id'],'status_changed',{'from':order['status'],'to':data.status,'received_cents':data.received_cents},oid)
    await send_live(bid,'status_changed',{'id':oid,'status':data.status,'folio':order['folio']})
    return {'ok':True,'status':data.status,'change_cents':(data.received_cents-order['total_cents']) if data.status=='paid' and data.received_cents is not None else 0}

@app.post('/api/businesses/{bid}/orders/{oid}/refund')
async def full_cash_refund(req:Request,bid:str,oid:str,data:FullCashRefund):
    # Devolución TOTAL en efectivo. Solo la persona dueña o administrador general.
    actor,_=require_business(req,bid,('owner',))
    reason=data.reason.strip()
    if len(reason)<8:fail(400,'Indica un motivo de al menos 8 caracteres')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        order=con.execute('SELECT * FROM orders WHERE business_id=? AND id=?',(bid,oid)).fetchone()
        if not order:fail(404,'Pedido no encontrado')
        if con.execute('SELECT 1 FROM restaurant_payments WHERE business_id=? AND order_id=?',(bid,oid)).fetchone():fail(409,'Devuelve cada cobro desde Servicio y cobros, por su método original')
        if order['refunded_at']:fail(409,'La devolución ya fue registrada')
        if order['status'] not in ('paid','ready','delivered') or not order['paid_at']:
            fail(409,'Solo se devuelven pedidos cobrados')
        shift=con.execute('SELECT id,opening_cents FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()
        if not shift:fail(409,'Abre un turno de caja antes de devolver efectivo')
        moves=con.execute('SELECT kind,amount_cents FROM cash_events WHERE shift_id=?',(shift['id'],)).fetchall()
        balance=shift['opening_cents']+sum(m['amount_cents']*(1 if m['kind'] in ('in','sale') else -1) for m in moves)
        if balance<order['total_cents']:
            fail(409,'El turno no dispone de efectivo suficiente para la devolución')
        timestamp=now()
        con.execute('UPDATE orders SET refunded_at=?,refund_reason=?,updated_at=? WHERE business_id=? AND id=? AND refunded_at IS NULL',
                    (timestamp,reason,timestamp,bid,oid))
        con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',
                    (tid(),shift['id'],bid,actor['id'],'refund',order['total_cents'],reason,timestamp,oid))
        audit(con,bid,actor['id'],'cash_refund',{'amount_cents':order['total_cents'],'reason':reason,'shift_id':shift['id']},oid)
    await send_live(bid,'status_changed',{'id':oid,'status':'refunded','folio':order['folio']})
    return {'ok':True,'status':'refunded','refund_cents':order['total_cents'],'refunded_at':timestamp}

@app.get('/api/public/{slug}')
def public_menu(slug:str,req:Request):
    b=public_business(slug)
    with connection() as con:
        p=con.execute('SELECT * FROM products WHERE business_id=? AND available=1 ORDER BY category,name',(b['id'],)).fetchall()
    with connection() as con:
        pref=con.execute('SELECT payment_mode FROM kt_finance_settings WHERE business_id=?',(b['id'],)).fetchone()
    effective_payment=pref['payment_mode'] if pref else ('after' if b.get('qr_mode')=='staff_approval' else 'before')
    response=JSONResponse({'business':{'payment_mode':effective_payment,'name':b['name'],'slug':b['slug'],'color':b['color'],'logo':b['logo'],'hero_image':b.get('hero_image'),'qr_mode':b.get('qr_mode','pay_first')},'products':[read_product(x) for x in p]})
    # Fijar identificador de dispositivo al abrir menú ANTES de intentar comprar.
    # Si se pierde la respuesta del POST, el reintento conserva la misma cookie.
    raw=req.cookies.get('ml_device','')
    if not 20<=len(raw)<=120:raw=secrets.token_urlsafe(24)
    response.set_cookie('ml_device',raw,httponly=True,secure=req.url.scheme=='https',samesite='lax',max_age=30*86400)
    response.headers['Cache-Control']='no-store'
    return response

@app.post('/api/public/{slug}/orders',status_code=201)
async def public_order(req:Request,slug:str,data:OrderData):
    b=public_business(slug)
    raw=req.cookies.get('ml_device','')
    if len(raw)<20 or len(raw)>120:raw=secrets.token_urlsafe(24)
    host=req.client.host if req.client else 'unknown'
    out=await create_order(b['id'],data,True,digest(raw),digest(host))
    response=JSONResponse(out,status_code=201)
    response.set_cookie('ml_device',raw,httponly=True,secure=req.url.scheme=='https',samesite='lax',max_age=30*86400)
    return response

@app.get('/api/public/{slug}/track/{oid}')
def public_tracking(slug:str,oid:str,token:str=''):
    b=public_business(slug)
    if len(token)<30:fail(403,'Código de seguimiento inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE');expire_pending(con,b['id'])
        order=con.execute('SELECT id,folio,status,total_cents,tracking_hash,created_at,refunded_at,split_at,kitchen_stage,settled_cents,paid_at,qr_mode FROM orders WHERE id=? AND business_id=? AND public_order=1',(oid,b['id'])).fetchone()
    if not order or not order['tracking_hash'] or not hmac.compare_digest(order['tracking_hash'],digest(token)):fail(404,'Seguimiento no encontrado')
    result={'folio':order['folio'],'status':'refunded' if order['refunded_at'] else order['status'],'total_cents':order['total_cents'],'created_at':order['created_at'],'kitchen_stage':order['kitchen_stage'],'qr_mode':order['qr_mode'],'remaining_cents':0 if order['paid_at'] else order['total_cents']-order['settled_cents']}
    if order['split_at']:
        with connection() as con:
            children=con.execute('SELECT folio,status,total_cents,refunded_at FROM orders WHERE business_id=? AND parent_order_id=? ORDER BY folio',(b['id'],oid)).fetchall()
        result['status']='split'
        result['accounts']=[{'folio':r['folio'],'status':'refunded' if r['refunded_at'] else r['status'],'total_cents':r['total_cents']} for r in children]
        result['total_cents']=sum(r['total_cents'] for r in children)
    return result

@app.get('/api/public/{slug}/board')
def waiting_screen(slug:str):
    b=public_business(slug)
    with connection() as con:
        rows=con.execute("SELECT folio,CASE WHEN kitchen_stage='preparing' THEN 'paid' WHEN kitchen_stage='ready' THEN 'ready' ELSE status END AS status FROM orders WHERE business_id=? AND business_day=? AND (kitchen_stage IN ('preparing','ready') OR (kitchen_stage IS NULL AND status IN ('paid','ready'))) AND status!='cancelled' AND refunded_at IS NULL ORDER BY updated_at DESC LIMIT 30",(b['id'],datetime.now(BUSINESS_TIMEZONE).strftime('%Y-%m-%d'))).fetchall()
    return {'business':b['name'],'ready':[r['folio'] for r in rows if r['status']=='ready'],'preparing':[r['folio'] for r in rows if r['status']=='paid']}

@app.get('/api/public/{slug}/qr.png')
def qr(slug:str,req:Request,table:str|None=None):
    b=public_business(slug)
    if table:
        with connection() as con:resolve_table(con,b['id'],table)
    url=(PUBLIC_BASE_URL or str(req.base_url).rstrip('/'))+'/pedido/'+quote(slug)
    if table:url+='?table='+quote(table,safe='')
    im=qrcode.make(url)
    stream=io.BytesIO();im.save(stream,format='PNG')
    return Response(stream.getvalue(),media_type='image/png',headers={'Cache-Control':'no-store'})

@app.get('/api/businesses/{bid}/staff')
def staff(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:
        rows=con.execute(f"""SELECT u.id,u.email,u.display_name,{ROLE_SQL} AS role,m.active,CASE WHEN arch.user_id IS NULL THEN 0 ELSE 1 END archived,
          COALESCE(ks.enabled,0) kiosk_seat_enabled,
          COALESCE(ks.suspended_plan,0) kiosk_suspended_plan
          FROM memberships m JOIN users u ON u.id=m.user_id
          LEFT JOIN kiosk_staff_seats ks ON ks.business_id=m.business_id AND ks.user_id=m.user_id
          LEFT JOIN archived_staff arch ON arch.business_id=m.business_id AND arch.user_id=m.user_id
          WHERE m.business_id=? ORDER BY archived,u.display_name""",(bid,)).fetchall()
    with connection() as con:
        result=[]
        for row in rows:
            item=serialize(row)
            item['modules']=employee_sections(con,bid,row['id'],row['role'])
            result.append(item)
    return {'staff':result}

@app.put('/api/businesses/{bid}/staff/{user_id}/modules')
def update_staff_modules(req:Request,bid:str,user_id:str,data:StaffModulesUpdate):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('SELECT role FROM memberships WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not row:fail(404,'Empleado no encontrado en este negocio')
        if row['role']=='owner':fail(403,'Los permisos del propietario no se pueden restringir')
        modules=save_employee_sections(con,bid,user_id,data.modules)
        audit(con,bid,actor['id'],'staff_modules_updated',{'user_id':user_id,'modules':modules})
    return {'ok':True,'modules':modules}

@app.post('/api/businesses/{bid}/staff')
def add_staff(req:Request,bid:str,data:StaffData):
    actor,_=require_business(req,bid,('owner',))
    email=data.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):fail(400,'Correo inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():fail(409,'Correo ya registrado: usa otro correo en esta versión')
        uid=tid()
        commercial=read_commercial_plan(bid)
        add_to_flowpass=(data.assign_flowpass or (commercial['plan'] is not None and commercial['flowpass_tier'] is not None and not commercial['orders']))
        add_to_kiosk=bool(commercial['plan'] in ('kiostap_esencial','kiostap_pro','combo_pro_negocio'))
        if add_to_kiosk:verify_kiosk_staff_add(con,bid)
        if data.role=='waiter' and add_to_flowpass:fail(422,'El perfil de mesero es exclusivo de KiosTap')
        if add_to_flowpass:verify_flowpass_staff_add(con,bid,data.role)
        con.execute('INSERT INTO users(id,email,display_name,password_hash,active) VALUES(?,?,?,?,1)',(uid,email,data.name.strip(),new_hash(data.password)))
        con.execute('INSERT INTO memberships VALUES(?,?,?,1)',(bid,uid,'kitchen' if data.role=='waiter' else data.role))
        if data.role=='waiter':con.execute("INSERT INTO restaurant_staff_roles VALUES(?,?,'waiter')",(bid,uid))
        modules=save_employee_sections(con,bid,uid,data.modules if data.modules is not None else list(EMPLOYEE_DEFAULTS[data.role]))
        if add_to_flowpass:assign_flowpass_staff(con,bid,uid)
        if add_to_kiosk:assign_kiosk_staff(con,bid,uid)
        audit(con,bid,actor['id'],'staff_created',{'user_id':uid,'role':data.role,'flowpass':add_to_flowpass,'kiosk':add_to_kiosk,'modules':modules})
    return {'id':uid}

@app.post('/api/businesses/{bid}/staff/{user_id}/deactivate')
def deactivate_staff(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    if actor['id']==user_id:fail(400,'No puedes desactivar tu propia cuenta')
    with connection() as con:
        result=con.execute("UPDATE memberships SET active=0 WHERE business_id=? AND user_id=? AND role!='owner'",(bid,user_id))
        if not result.rowcount:fail(404,'Empleado no encontrado')
        con.execute('UPDATE flowpass_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        audit(con,bid,actor['id'],'staff_deactivated',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/archive')
def archive_staff(req:Request,bid:str,user_id:str):
    """Remove a former employee from the normal roster without deleting sales/audit history."""
    actor,_=require_business(req,bid,('owner',))
    if actor['id']==user_id:fail(403,'No puedes retirar tu propia cuenta')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        member=con.execute("SELECT role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not member:fail(404,'Cuenta no encontrada en este negocio')
        if member['role']=='owner':fail(403,'No se puede retirar al dueño del negocio')
        if con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(409,'Esta cuenta ya está retirada')
        con.execute('UPDATE memberships SET active=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('INSERT INTO archived_staff VALUES(?,?,?)',(bid,user_id,now()))
        con.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('UPDATE flowpass_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        # Invalidate the employee's old browser sessions. If they work for another
        # business they can sign in again and keep access to that other business.
        con.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
        audit(con,bid,actor['id'],'staff_archived',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/restore')
def restore_staff(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        member=con.execute("SELECT role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not member:fail(404,'Cuenta no encontrada')
        if member['role']=='owner':fail(403,'No se puede modificar al dueño')
        if not con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(409,'La cuenta no está retirada')
        # Restore as inactive, never silently grant a seat or live access.
        con.execute('DELETE FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('UPDATE memberships SET active=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        audit(con,bid,actor['id'],'staff_restored_inactive',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/kiosk-seats/{user_id}/enable')
def enable_kiosk_seat(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT role,active FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not m or m['role']=='owner' or not m['active'] or con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():
            fail(400,'Activa primero la cuenta del empleado')
        assigned=con.execute('SELECT enabled FROM kiosk_staff_seats WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not assigned or not assigned['enabled']:
            verify_kiosk_staff_add(con,bid)
            assign_kiosk_staff(con,bid,user_id)
        audit(con,bid,actor['id'],'kiosk_seat_enabled',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/kiosk-seats/{user_id}/disable')
def disable_kiosk_seat(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not m or m['role']=='owner':fail(404,'Empleado no encontrado')
        con.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        audit(con,bid,actor['id'],'kiosk_seat_disabled',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/reset-password')
def reset_staff_password(req:Request,bid:str,user_id:str,data:ResetStaffPassword):
    actor,_=require_business(req,bid,('owner',))
    if actor['id']==user_id:fail(400,'Usa cambiar mi contraseña para tu cuenta')
    with connection() as con:
        member=con.execute('SELECT role FROM memberships WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not member or member['role']=='owner':fail(403,'Solo puedes restablecer claves de empleados')
        con.execute('UPDATE users SET password_hash=? WHERE id=?',(new_hash(data.new_password),user_id))
        con.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
        audit(con,bid,actor['id'],'staff_password_reset',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/reactivate')
def reactivate_staff(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT role,active FROM memberships WHERE business_id=? AND user_id=? AND role!='owner'",(bid,user_id)).fetchone()
        if not m:fail(404,'Empleado no encontrado')
        if con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(409,'Cuenta retirada. Restáurala antes de activarla')
        license=con.execute('SELECT plan FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone()
        if license:
            from commercial_plans import PLANS
            if PLANS[license['plan']]['orders']:verify_kiosk_staff_add(con,bid)
        result=con.execute("UPDATE memberships SET active=1 WHERE business_id=? AND user_id=? AND role!='owner'",(bid,user_id))
        if not result.rowcount:fail(404,'Empleado no encontrado')
        if license and PLANS[license['plan']]['orders']:assign_kiosk_staff(con,bid,user_id)
        audit(con,bid,actor['id'],'staff_reactivated',{'user_id':user_id})
    return {'ok':True}


@app.post('/api/businesses/{bid}/flowpass-seats/{user_id}/enable')
def enable_flowpass_seat(bid:str,user_id:str,req:Request):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT active,role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not m or m['role']=='owner' or not m['active']:fail(400,'Empleado no disponible')
        if con.execute('SELECT 1 FROM restaurant_staff_roles WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(422,'El perfil de mesero es exclusivo de KiosTap')
        assigned=con.execute('SELECT enabled FROM flowpass_staff_seats WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not assigned or not assigned['enabled']:
            verify_flowpass_staff_add(con,bid,m['role'])
            assign_flowpass_staff(con,bid,user_id)
        audit(con,bid,actor['id'],'flowpass_seat_enabled',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/flowpass-seats/{user_id}/disable')
def disable_flowpass_seat(bid:str,user_id:str,req:Request):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        changed=con.execute('UPDATE flowpass_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        if not changed.rowcount:fail(404,'Lugar FlowPass no encontrado')
        audit(con,bid,actor['id'],'flowpass_seat_disabled',{'user_id':user_id})
    return {'ok':True}

@app.put('/api/businesses/{bid}/branding')
def branding(req:Request,bid:str,data:BrandData):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('UPDATE businesses SET name=?,color=? WHERE id=?',(data.name.strip(),data.color,bid))
        audit(con,bid,actor['id'],'branding_updated')
    return {'ok':True}


@app.post('/api/businesses/{bid}/logo')
async def upload_logo(req:Request,bid:str,file:UploadFile=File(...)):
    actor,_=require_business(req,bid,('owner',))
    raw=await file.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:fail(413,'Logo demasiado pesado')
    try:
        picture=Image.open(io.BytesIO(raw));picture.verify()
        picture=Image.open(io.BytesIO(raw))
        if picture.format not in ('PNG','JPEG','WEBP'):fail(400,'Formato no permitido')
        picture.thumbnail((512,512));picture=picture.convert('RGBA')
        folder=MEDIA/bid;folder.mkdir(parents=True,exist_ok=True)
        filename='logo-'+tid()+'.webp';picture.save(folder/filename,'WEBP',quality=85)
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError):fail(400,'Imagen inválida')
    uri='/uploads/'+bid+'/'+filename
    with connection() as con:
        con.execute('UPDATE businesses SET logo=? WHERE id=?',(uri,bid))
        audit(con,bid,actor['id'],'logo_updated')
    return {'url':uri}

def _remove_previous_hero(bid: str, uri: str | None):
    """Only clean the replaced asset under this tenant's uploads directory."""
    if not uri or not uri.startswith('/uploads/' + bid + '/hero-'):
        return
    filename = uri.rsplit('/', 1)[-1]
    if not re.fullmatch(r'hero-[0-9a-f-]{36}\.webp', filename):
        return
    try:
        (MEDIA / bid / filename).unlink(missing_ok=True)
    except OSError:
        pass


@app.post('/api/businesses/{bid}/hero')
async def upload_business_hero(req: Request, bid: str, file: UploadFile = File(...)):
    """Owner-only, size-limited and re-encoded business cover stored on persistent disk."""
    actor, _ = require_business(req, bid, ('owner',))
    raw = await file.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        fail(413, 'La portada supera 4 MB')
    try:
        source = Image.open(io.BytesIO(raw))
        source.verify()
        source = Image.open(io.BytesIO(raw))
        if source.format not in ('PNG', 'JPEG', 'WEBP') or getattr(source, 'is_animated', False):
            fail(400, 'Usa una imagen PNG, JPG o WebP estática')
        # iPhone JPEG EXIF orientation must be applied before stripping metadata.
        source = ImageOps.exif_transpose(source)
        source.thumbnail((1800, 1000))
        # Re-encode without client metadata or EXIF.
        image = source.convert('RGB')
        folder = MEDIA / bid
        folder.mkdir(parents=True, exist_ok=True)
        filename = 'hero-' + tid() + '.webp'
        output = folder / filename
        image.save(output, 'WEBP', quality=83, method=5)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        fail(400, 'La imagen no es válida')
    uri = '/uploads/' + bid + '/' + filename
    try:
        with connection() as con:
            old = con.execute('SELECT hero_image FROM businesses WHERE id=?', (bid,)).fetchone()
            if not old:
                fail(404, 'Negocio no encontrado')
            con.execute('UPDATE businesses SET hero_image=? WHERE id=?', (uri, bid))
            audit(con, bid, actor['id'], 'hero_updated')
    except Exception:
        output.unlink(missing_ok=True)
        raise
    _remove_previous_hero(bid, old['hero_image'])
    return {'url': uri}


@app.delete('/api/businesses/{bid}/hero')
def delete_business_hero(req: Request, bid: str):
    actor, _ = require_business(req, bid, ('owner',))
    with connection() as con:
        old = con.execute('SELECT hero_image FROM businesses WHERE id=?', (bid,)).fetchone()
        if not old:
            fail(404, 'Negocio no encontrado')
        con.execute('UPDATE businesses SET hero_image=NULL WHERE id=?', (bid,))
        audit(con, bid, actor['id'], 'hero_removed')
    _remove_previous_hero(bid, old['hero_image'])
    return {'ok': True}


@app.get('/api/businesses/{bid}/audit')
def audit_log(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:
        rows=con.execute('''SELECT a.id,a.action,a.details,a.created_at,u.display_name AS actor FROM audit a LEFT JOIN users u ON u.id=a.actor_id WHERE a.business_id=? ORDER BY a.id DESC LIMIT 150''',(bid,)).fetchall()
    return {'events':[serialize(r) for r in rows]}

def report_data(con,bid):
    # Venta bruta en día del cobro; devolución en día de devolución.
    # Mantiene ambas operaciones auditables, incluidos cierres de caja distintos.
    # Process the entire order history incrementally: no silent 30k-row truncation.
    # EXISTS uses the business/order payment index and avoids materializing a huge
    # set of payment IDs merely to distinguish legacy from service-managed sales.
    rows=con.execute("""SELECT o.id,o.items,o.total_cents,o.paid_at,o.refunded_at,
      EXISTS(SELECT 1 FROM restaurant_payments p
             WHERE p.business_id=o.business_id AND p.order_id=o.id) AS has_tender
      FROM orders o WHERE o.business_id=?
        AND o.status IN ('paid','ready','delivered') AND o.paid_at IS NOT NULL
      ORDER BY o.paid_at DESC""",(bid,))
    day=defaultdict(int);hour=defaultdict(int);product=defaultdict(lambda:[0,0])
    gross=0;refunded=0;count=0;refunded_count=0;gross_order_count=0
    for row in rows:
        gross_order_count+=1
        sold_at=datetime.fromisoformat(row['paid_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['total_cents']
        recorded=bool(row['has_tender'])
        if not recorded:
            gross+=value
            day[sold_at.strftime('%Y-%m-%d')]+=value
            hour[sold_at.strftime('%Y-%m-%dT%H')]+=value
        is_refunded=bool(row['refunded_at'])
        if is_refunded:
            refunded_count+=1
            # Legacy full refunds and new payment-level refunds are distinct ledgers.
            # The latter are booked below, so do not subtract both for one order.
            if not recorded:
                refunded+=value
                refund_at=datetime.fromisoformat(row['refunded_at']).astimezone(BUSINESS_TIMEZONE)
                day[refund_at.strftime('%Y-%m-%d')]-=value
                hour[refund_at.strftime('%Y-%m-%dT%H')]-=value
        else:
            count+=1
            for item in json.loads(row['items']):
                p=product[item['name']];p[0]+=item['quantity'];p[1]+=item['subtotal_cents']
    # Recorded partial tenders count on their own collection date, once only.
    for row in con.execute('SELECT amount_cents,created_at FROM restaurant_payments WHERE business_id=?',(bid,)):
        at=datetime.fromisoformat(row['created_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['amount_cents'];gross+=value
        day[at.strftime('%Y-%m-%d')]+=value;hour[at.strftime('%Y-%m-%dT%H')]+=value
    for row in con.execute('SELECT amount_cents,created_at FROM restaurant_refunds WHERE business_id=?',(bid,)):
        at=datetime.fromisoformat(row['created_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['amount_cents'];refunded+=value
        day[at.strftime('%Y-%m-%d')]-=value;hour[at.strftime('%Y-%m-%dT%H')]-=value
    # Quick sales are independent payments and must be counted exactly once;
    # manual expenses are intentionally excluded from revenue.
    manual_sales=con.execute("SELECT amount_cents,created_at FROM kt_manual_entries WHERE business_id=? AND kind='sale'",(bid,))
    manual_sales_count=0
    for row in manual_sales:
        manual_sales_count+=1
        at=datetime.fromisoformat(row['created_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['amount_cents'];gross+=value
        day[at.strftime('%Y-%m-%d')]+=value;hour[at.strftime('%Y-%m-%dT%H')]+=value
    net=gross-refunded
    return {'total_cents':net,'net_cents':net,'gross_cents':gross,'refunded_cents':refunded,
            'count':count,'gross_count':gross_order_count,'refunded_count':refunded_count,'manual_sales_count':manual_sales_count,
            'by_day':dict(sorted(day.items())), 'by_hour':dict(sorted(hour.items())),
            'by_product':[{'name':k,'quantity':v[0],'sales_cents':v[1]} for k,v in sorted(product.items(),key=lambda x:-x[1][1])]}

@app.get('/api/businesses/{bid}/reports')
def reports(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:r=report_data(con,bid)
    return r

@app.get('/api/businesses/{bid}/reports.xlsx')
def excel_report(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:r=report_data(con,bid)
    w=Workbook();s=w.active;s.title='Resumen'
    for label,value in [('Ventas brutas MXN',r['gross_cents']/100),('Devoluciones MXN',r['refunded_cents']/100),
                        ('Ventas netas MXN',r['net_cents']/100),('Órdenes vigentes',r['count']),
                        ('Órdenes devueltas',r['refunded_count'])]:s.append([label,value])
    for title,header,rows in [
        ('Por día',['Fecha','Ventas MXN'],[[k,v/100] for k,v in r['by_day'].items()]),
        ('Por hora',['Hora','Ventas MXN'],[[k,v/100] for k,v in r['by_hour'].items()]),
        ('Por producto',['Producto','Cantidad','Ventas MXN'],[[p['name'],p['quantity'],p['sales_cents']/100] for p in r['by_product']])]:
        t=w.create_sheet(title);t.append(header)
        for row in rows:t.append(row)
        for cell in t[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='177B62')
        t.column_dimensions['A'].width=38;t.column_dimensions['B'].width=20;t.column_dimensions['C'].width=18
    out=io.BytesIO();w.save(out);out.seek(0)
    return StreamingResponse(out,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="mesa_lista_reporte.xlsx"'})

class OpenShift(BaseModel): opening_cents:int=Field(ge=0,le=100000000)
class CloseShift(BaseModel): counted_cents:int=Field(ge=0,le=100000000)
class CashMove(BaseModel):
    kind:str=Field(pattern='^(in|out)$')
    amount_cents:StrictInt=Field(gt=0,le=100000000)
    note:str=Field(min_length=3,max_length=180)
    # Check missing fields after authorization to preserve permission semantics.
    client_key:str|None=Field(default=None,min_length=12,max_length=80)
    shift_id:str|None=Field(default=None,min_length=1,max_length=80)
@app.get('/api/businesses/{bid}/shift')
def shift(req:Request,bid:str):
    require_business(req,bid,('owner','cashier'))
    with connection() as con:
        s=con.execute('SELECT * FROM shifts WHERE business_id=? ORDER BY opened_at DESC LIMIT 1',(bid,)).fetchone()
        if not s:return {'shift':None}
        ev=con.execute('SELECT * FROM cash_events WHERE shift_id=? ORDER BY created_at DESC',(s['id'],)).fetchall()
    data=serialize(s);data['events']=[serialize(v) for v in ev]
    data['expected_cents']=s['opening_cents']+sum(v['amount_cents']*(1 if v['kind'] in ('in','sale') else -1) for v in ev)
    return {'shift':data}
@app.post('/api/businesses/{bid}/shift/open')
def open_shift(req:Request,bid:str,data:OpenShift):
    u,_=require_business(req,bid,('owner','cashier'))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT 1 FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone():fail(409,'Ya hay un turno abierto')
        con.execute('INSERT INTO shifts(id,business_id,opened_by,opening_cents,opened_at) VALUES(?,?,?,?,?)',(tid(),bid,u['id'],data.opening_cents,now()))
        audit(con,bid,u['id'],'shift_open',{'opening_cents':data.opening_cents})
    return {'ok':True}
@app.post('/api/businesses/{bid}/shift/movement')
def cash_movement(req:Request,bid:str,data:CashMove):
    u,_=require_business(req,bid,('owner',))
    if not data.client_key or not data.shift_id:
        fail(428,'Actualiza la aplicación antes de registrar movimientos de caja')
    note=data.note.strip()
    if len(note)<3:fail(422,'Indica un motivo de al menos 3 caracteres')
    payload=json.dumps([u['id'],data.shift_id,data.kind,data.amount_cents,note],ensure_ascii=False,separators=(',',':'))
    fingerprint=hmac.new(TRACK_KEY,payload.encode(),hashlib.sha256).hexdigest()
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        previous=con.execute('SELECT request_hash,event_id FROM cash_movement_requests WHERE business_id=? AND client_key=?',(bid,data.client_key)).fetchone()
        if previous:
            if not hmac.compare_digest(previous['request_hash'],fingerprint):
                fail(409,'Esta clave ya corresponde a otro movimiento de caja')
            return {'ok':True,'event_id':previous['event_id']}
        s=con.execute('SELECT * FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()
        if not s:fail(409,'No hay turno abierto')
        if s['id']!=data.shift_id:fail(409,'El turno cambió. Revisa la caja antes de registrar el movimiento')
        balance=s['opening_cents']+con.execute("SELECT coalesce(sum(CASE WHEN kind IN ('in','sale') THEN amount_cents ELSE -amount_cents END),0) FROM cash_events WHERE shift_id=?",(s['id'],)).fetchone()[0]
        if data.kind=='out' and data.amount_cents>balance:
            fail(409,'El retiro supera el efectivo disponible en el turno')
        event_id=tid()
        con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',(event_id,s['id'],bid,u['id'],data.kind,data.amount_cents,note,now(),None))
        con.execute('INSERT INTO cash_movement_requests VALUES(?,?,?,?)',(bid,data.client_key,fingerprint,event_id))
        audit(con,bid,u['id'],'cash_movement',{'type':data.kind,'amount_cents':data.amount_cents,'note':note})
    return {'ok':True,'event_id':event_id}
@app.post('/api/businesses/{bid}/shift/close')
def close_shift(req:Request,bid:str,data:CloseShift):
    u,_=require_business(req,bid,('owner','cashier'))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        s=con.execute('SELECT * FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()
        if not s:fail(409,'No hay turno abierto')
        events=con.execute('SELECT kind,amount_cents FROM cash_events WHERE shift_id=?',(s['id'],)).fetchall()
        expected=s['opening_cents']+sum(e['amount_cents']*(1 if e['kind'] in ('in','sale') else -1) for e in events)
        con.execute('UPDATE shifts SET closed_at=?,closing_cents=? WHERE id=?',(now(),data.counted_cents,s['id']))
        audit(con,bid,u['id'],'shift_closed',{'counted':data.counted_cents,'expected':expected,'difference':data.counted_cents-expected})
    return {'expected_cents':expected,'difference_cents':data.counted_cents-expected}

def platform_auth(req:Request):
    # Validar cookie HttpOnly de sesión. En producción NO se admite Bearer.
    # Antes de este ajuste el panel de plataforma requería un Bearer aunque
    # los navegadores nuevos lo eliminan; eso bloqueaba la consola comercial.
    u=require_login(req)
    if u.get('is_platform_admin'):return u
    fail(403,'Solo el administrador general puede realizar esta acción')

@app.get('/api/platform/businesses')
def platform_list(req:Request):
    platform_auth(req)
    with connection() as con:
        rows=con.execute('''SELECT b.id,b.slug,b.name,b.active,b.subscription,b.created_at,
               fe.status AS flowpass_status,fe.paid_until AS flowpass_paid_until
               FROM businesses b LEFT JOIN feature_entitlements fe
               ON fe.business_id=b.id AND fe.feature='flowpass'
               ORDER BY b.created_at DESC LIMIT 1000''').fetchall()
    from feature_access import licensed
    return {'businesses':[{**serialize(x), 'flowpass_active': licensed(x['flowpass_status'], x['flowpass_paid_until'], bool(x['active']))} for x in rows]}
@app.put('/api/platform/businesses/{bid}')
def platform_update(req:Request,bid:str,data:PlatformUpdate):
    platform_auth(req)
    with connection() as con:
        r=con.execute('UPDATE businesses SET active=?,subscription=? WHERE id=?',(int(data.active),data.subscription,bid))
        if not r.rowcount:fail(404,'Negocio no encontrado')
        audit(con,bid,None,'subscription_updated',{'active':data.active,'subscription':data.subscription})
    return {'ok':True}

@app.post('/api/platform/businesses',status_code=201)
def platform_create_business(req:Request,data:Register):
    administrator=platform_auth(req)
    if administrator.get('id') is None:fail(403,'Usa una sesión personal para crear negocios')
    email=data.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):fail(400,'Correo inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():fail(409,'El correo del dueño ya está registrado')
        if con.execute('SELECT 1 FROM businesses WHERE slug=?',(data.slug,)).fetchone():fail(409,'Identificador en uso')
        owner_id,bid=tid(),tid()
        con.execute('INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)',(owner_id,email,data.name.strip(),new_hash(data.password)))
        con.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',(bid,data.slug,data.business_name.strip(),now()))
        con.execute("INSERT INTO memberships VALUES(?,?,'owner',1)",(bid,owner_id))
        audit(con,bid,administrator['id'],'platform_business_created',{'owner_id':owner_id})
    return {'business_id':bid,'owner_id':owner_id,'slug':data.slug}

@app.websocket('/api/live/{bid}')
async def live(ws:WebSocket,bid:str):
    origin=ws.headers.get('origin','')
    if origin:
        url=urlsplit(origin)
        allowed_scheme='https' if ws.url.scheme=='wss' else 'http'
        if url.scheme != allowed_scheme or url.netloc.lower()!=ws.url.netloc.lower():
            await ws.close(code=1008);return
    elif operating_mode() == 'production':
        await ws.close(code=1008);return
    await ws.accept()
    registered=False
    try:
        data=await asyncio.wait_for(ws.receive_json(),timeout=8)
        token=ws.cookies.get('kt_session','')
        if not token and operating_mode()!='production' and os.getenv('MESA_LEGACY_BEARER_AUTH','1')=='1':
            token=str(data.get('token','')) if isinstance(data,dict) else ''
        if not websocket_authorized(token,bid):
            await ws.close(code=1008);return
        app.state.ws_tokens[ws]=token
        app.state.ws_connections[bid].add(ws)
        registered=True
        await ws.send_json({'type':'connected','business_id':bid,
                            'payload':{'online':len(app.state.ws_connections[bid])}})
        await send_live(bid,'presence_changed',{'online':len(app.state.ws_connections[bid])})
        while True:
            # El navegador manda un latido para detectar redes inestables.
            # La validación recurrente impide que una sesión revocada permanezca viva.
            try:
                message=await asyncio.wait_for(ws.receive_text(),timeout=18)
            except asyncio.TimeoutError:
                message=''
            if not websocket_authorized(token,bid):
                await ws.close(code=1008)
                return
            if message=='ping':
                await ws.send_json({'type':'pong','business_id':bid})
    except (WebSocketDisconnect,asyncio.TimeoutError,RuntimeError):
        pass
    finally:
        app.state.ws_connections[bid].discard(ws)
        app.state.ws_tokens.pop(ws,None)
        if registered:
            await send_live(bid,'presence_changed',{'online':len(app.state.ws_connections[bid])})


# --- Inventory / recipe / historical cost: KiosTap commercial (owner only) ---
class InventoryIngredient(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    unit:str=Field(min_length=1,max_length=20)
    stock_milli:int=Field(ge=0,le=1000000000)
    alert_milli:int=Field(default=0,ge=0,le=1000000000)
    cost_per_unit_cents:int|None=Field(default=None,ge=0,le=10000000)
class InventoryUpdate(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    unit:str=Field(min_length=1,max_length=20)
    alert_milli:int=Field(ge=0,le=1000000000)
    cost_per_unit_cents:int|None=Field(default=None,ge=0,le=10000000)
class InventoryAdjust(BaseModel):
    delta_milli:int=Field(ge=-1000000000,le=1000000000)
    reason:str=Field(min_length=3,max_length=180)
class RecipePart(BaseModel):
    ingredient_id:str=Field(min_length=1,max_length=100)
    quantity_milli:int=Field(gt=0,le=1000000000)
class RecipeData(BaseModel):
    ingredients:list[RecipePart]=Field(max_length=30)

@app.get('/api/businesses/{bid}/inventory')
def inventory_list(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:
        ingredients=con.execute('SELECT * FROM inventory_ingredients WHERE business_id=? ORDER BY name',(bid,)).fetchall()
        extra_recipes=con.execute('SELECT * FROM inventory_extra_recipes WHERE business_id=?',(bid,)).fetchall()
        recipes=con.execute('SELECT * FROM inventory_recipes WHERE business_id=? ORDER BY product_id',(bid,)).fetchall()
        movements=con.execute('SELECT * FROM inventory_movements WHERE business_id=? ORDER BY id DESC LIMIT 100',(bid,)).fetchall()
    return {'ingredients':[serialize(x) for x in ingredients], 'recipes':[serialize(x) for x in recipes],'extra_recipes':[serialize(x) for x in extra_recipes],
            'movements':[serialize(x) for x in movements]}

@app.post('/api/businesses/{bid}/inventory/ingredients',status_code=201)
def inventory_create(req:Request,bid:str,data:InventoryIngredient):
    actor,_=require_business(req,bid,('owner',))
    iid=tid()
    with connection() as con:
        con.execute('''INSERT INTO inventory_ingredients
          (business_id,id,name,unit,stock_milli,alert_milli,cost_per_unit_cents) VALUES (?,?,?,?,?,?,?)''',
          (bid,iid,data.name.strip(),data.unit.strip(),data.stock_milli,data.alert_milli,data.cost_per_unit_cents))
        audit(con,bid,actor['id'],'inventory_created',{'ingredient_id':iid})
        if data.stock_milli:
            con.execute('''INSERT INTO inventory_movements
              (business_id,ingredient_id,delta_milli,reason,actor_id,recorded_at)
              VALUES (?,?,?,?,?,?)''',(bid,iid,data.stock_milli,'Existencia inicial',actor['id'],now()))
    return {'id':iid}

@app.put('/api/businesses/{bid}/inventory/ingredients/{iid}')
def inventory_update(req:Request,bid:str,iid:str,data:InventoryUpdate):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        current=con.execute('SELECT unit FROM inventory_ingredients WHERE business_id=? AND id=?',(bid,iid)).fetchone()
        if not current:fail(404,'Ingrediente inexistente en este negocio')
        # Changing units would reinterpret stored stock, historical ledger and recipes.
        if current['unit']!=data.unit.strip():fail(409,'La unidad de medida no se puede cambiar; crea un ingrediente nuevo')
        row=con.execute('''UPDATE inventory_ingredients SET name=?,unit=?,alert_milli=?,cost_per_unit_cents=?
          WHERE business_id=? AND id=?''',(data.name.strip(),data.unit.strip(),data.alert_milli,
          data.cost_per_unit_cents,bid,iid))
        if row.rowcount!=1:fail(404,'Ingrediente inexistente en este negocio')
        audit(con,bid,actor['id'],'inventory_updated',{'ingredient_id':iid})
    return {'ok':True}

@app.post('/api/businesses/{bid}/inventory/ingredients/{iid}/adjust')
def inventory_adjust(req:Request,bid:str,iid:str,data:InventoryAdjust):
    actor,_=require_business(req,bid,('owner',))
    if data.delta_milli==0:fail(400,'El ajuste no puede ser cero')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        changed=con.execute('''UPDATE inventory_ingredients SET stock_milli=stock_milli+?
          WHERE business_id=? AND id=? AND stock_milli+?>=0''',(data.delta_milli,bid,iid,data.delta_milli))
        if changed.rowcount!=1:fail(409,'Ingrediente ajeno, inexistente o existencias insuficientes')
        con.execute('''INSERT INTO inventory_movements
          (business_id,ingredient_id,delta_milli,reason,actor_id,recorded_at)
          VALUES (?,?,?,?,?,?)''',(bid,iid,data.delta_milli,data.reason.strip(),actor['id'],now()))
        audit(con,bid,actor['id'],'inventory_adjusted',{'ingredient_id':iid,'delta_milli':data.delta_milli,'reason':data.reason.strip()})
    return {'ok':True}

@app.put('/api/businesses/{bid}/inventory/products/{pid}/recipe')
def inventory_recipe(req:Request,bid:str,pid:str,data:RecipeData):
    actor,_=require_business(req,bid,('owner',))
    ids=[part.ingredient_id for part in data.ingredients]
    if len(ids)!=len(set(ids)):fail(400,'Ingrediente repetido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if not con.execute('SELECT 1 FROM products WHERE business_id=? AND id=?',(bid,pid)).fetchone():
            fail(404,'Producto inexistente en este negocio')
        for part in data.ingredients:
            if not con.execute('SELECT 1 FROM inventory_ingredients WHERE business_id=? AND id=?',(bid,part.ingredient_id)).fetchone():
                fail(400,'Ingrediente inexistente o ajeno al negocio')
        con.execute('DELETE FROM inventory_recipes WHERE business_id=? AND product_id=?',(bid,pid))
        for part in data.ingredients:
            con.execute('''INSERT INTO inventory_recipes(business_id,product_id,ingredient_id,quantity_milli)
              VALUES(?,?,?,?)''',(bid,pid,part.ingredient_id,part.quantity_milli))
        audit(con,bid,actor['id'],'recipe_updated',{'product_id':pid,'ingredient_count':len(ids)})
    return {'ok':True}

@app.put('/api/businesses/{bid}/inventory/products/{pid}/extras/{eid}/recipe')
def inventory_extra_recipe(req:Request,bid:str,pid:str,eid:str,data:RecipeData):
    actor,_=require_business(req,bid,('owner',))
    ids=[part.ingredient_id for part in data.ingredients]
    if len(ids)!=len(set(ids)):fail(400,'Ingrediente repetido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        product=con.execute('SELECT extras FROM products WHERE business_id=? AND id=?',(bid,pid)).fetchone()
        if not product or not any(e['id']==eid for e in json.loads(product['extras'])):fail(404,'Extra inexistente en este producto')
        for part in data.ingredients:
            if not con.execute('SELECT 1 FROM inventory_ingredients WHERE business_id=? AND id=?',(bid,part.ingredient_id)).fetchone():fail(400,'Ingrediente inexistente o ajeno al negocio')
        con.execute('DELETE FROM inventory_extra_recipes WHERE business_id=? AND product_id=? AND extra_id=?',(bid,pid,eid))
        for part in data.ingredients:
            con.execute('INSERT INTO inventory_extra_recipes VALUES(?,?,?,?,?)',(bid,pid,eid,part.ingredient_id,part.quantity_milli))
        audit(con,bid,actor['id'],'extra_recipe_updated',{'product_id':pid,'extra_id':eid,'ingredient_count':len(ids)})
    return {'ok':True}

@app.get('/api/businesses/{bid}/profitability')
def inventory_report(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:return inventory_profitability(con,bid)

@app.get('/api/health')
def health():
    try:
        with connection() as con:
            con.execute('SELECT 1').fetchone()
        return {'status':'ok','mode': operating_mode()}
    except sqlite3.Error:
        return JSONResponse({'status':'unavailable'}, status_code=503)

@app.get('/')
def root():return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/cloud')
def cloud():return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/simple')
def simple_workspace():
    # KiosTap Simple is the production default, also served from / and /cloud.
    return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/classic')
def classic_workspace():
    # Emergency compatibility view only. Not linked from the daily workflow.
    # Uses the same API, data and permissions; never creates another tenant.
    return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/kiostap_simple_v32.css')
def kiostap_simple_v32_css():
    return FileResponse(WEB/'kiostap_simple_v32.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/kiostap_prismatic_phase1.css')
def kiostap_prismatic_phase1_css():
    return FileResponse(WEB/'kiostap_prismatic_phase1.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/prismatic_motion_v1.css')
def prismatic_motion_css():
    return FileResponse(WEB/'prismatic_motion_v1.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/prismatic_motion_v1.js')
def prismatic_motion_js():
    return FileResponse(WEB/'prismatic_motion_v1.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_feedback_v4.css')
def visual_feedback_v4_css():
    return FileResponse(WEB/'visual_feedback_v4.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_feedback_v4.js')
def visual_feedback_v4_js():
    return FileResponse(WEB/'visual_feedback_v4.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v3.css')
def visual_v3_css():
    return FileResponse(WEB/'visual_experience_v3.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v3.js')
def visual_v3_js():
    return FileResponse(WEB/'visual_experience_v3.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v1.css')
def visual_experience_css():
    return FileResponse(WEB/'visual_experience_v1.css', media_type='text/css', headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v1.js')
def visual_experience_js():
    return FileResponse(WEB/'visual_experience_v1.js', media_type='application/javascript', headers={'Cache-Control':'public, max-age=300'})

@app.get('/customer_qr_v20.css')
def customer_qr_v20_css():
    return FileResponse(WEB/'customer_qr_v20.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

# Administrative CSS is served through explicit routes. The web directory is not
# mounted as a public static folder; missing routes left iPhone views unstyled.
@app.get('/admin_contrast_v46.css')
def admin_contrast_v46_css():
    return FileResponse(WEB/'admin_contrast_v46.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/admin_center_v47.css')
def admin_center_v47_css():
    return FileResponse(WEB/'admin_center_v47.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/control_drawer_v20.css')
def control_drawer_v20_css():
    return FileResponse(WEB/'control_drawer_v20.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/kiostap_integrated_shell_v18.css')
def kiostap_integrated_shell_css():
    return FileResponse(WEB/'kiostap_integrated_shell_v18.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/brand_contrast_v21.js')
def brand_contrast_v21_js():
    return FileResponse(WEB/'brand_contrast_v21.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/brand_contrast_v21.css')
def brand_contrast_v21_css():
    return FileResponse(WEB/'brand_contrast_v21.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/menu_ocr_free_v28.js')
def menu_ocr_free_v28_js():
    return FileResponse(WEB/'menu_ocr_free_v28.js',media_type='application/javascript',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/menu_import_v26.css')
def menu_import_v26_css():
    return FileResponse(WEB/'menu_import_v26.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/kiostap_login_v38.css')
def kiostap_login_v38_css():
    return FileResponse(WEB/'kiostap_login_v38.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/mobile_cart_v25.css')
def mobile_cart_v25_css():
    return FileResponse(WEB/'mobile_cart_v25.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/iphone_layout_v23.css')
def iphone_layout_v23_css():
    return FileResponse(WEB/'iphone_layout_v23.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_simple_v34.css')
def flowpass_simple_v34_css():
    return FileResponse(WEB/'flowpass_simple_v34.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_simple_v34.js')
def flowpass_simple_v34_js():
    return FileResponse(WEB/'flowpass_simple_v34.js',media_type='application/javascript',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_unified_shell_v22.css')
def flowpass_unified_shell_v22_css():
    return FileResponse(WEB/'flowpass_unified_shell_v22.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_unified_shell_v22.js')
def flowpass_unified_shell_v22_js():
    return FileResponse(WEB/'flowpass_unified_shell_v22.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_prismatic_v21.css')
def flowpass_prismatic_v21_css():
    return FileResponse(WEB/'flowpass_prismatic_v21.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_prismatic_v21.js')
def flowpass_prismatic_v21_js():
    return FileResponse(WEB/'flowpass_prismatic_v21.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/premium.css')
def premium_css():return FileResponse(WEB/'premium.css',media_type='text/css')
@app.get('/prismatic_glass.css')
def prismatic_glass_css():return FileResponse(WEB/'prismatic_glass.css',media_type='text/css')
@app.get('/prismatic_glass.js')
def prismatic_glass_js():return FileResponse(WEB/'prismatic_glass.js',media_type='application/javascript')
@app.get('/prismatic_ui_v24.css')
def prismatic_ui_v24_css():return FileResponse(WEB/'prismatic_ui_v24.css',media_type='text/css')
@app.get('/prismatic_ui_v24.js')
def prismatic_ui_v24_js():return FileResponse(WEB/'prismatic_ui_v24.js',media_type='application/javascript')
@app.get('/cookie_auth_v044.js')
def cookie_auth_script():return FileResponse(WEB/'cookie_auth_v044.js',media_type='application/javascript',headers={'Cache-Control':'no-store'})
@app.get('/premium_online.js')
def premium_online_js():return FileResponse(WEB/'premium_online.js',media_type='application/javascript',headers={'Cache-Control':'no-cache, must-revalidate'})
@app.get('/demo-clasica')
@app.get('/demo-premium')
def classic():return FileResponse(WEB/'demo_v08.html')
@app.get('/pedido/{slug}')
def guest(slug:str):return FileResponse(WEB/'pedido.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/espera/{slug}')
def pantalla(slug:str):return FileResponse(WEB/'espera.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/piloto')
def pilot_guide():return FileResponse(WEB/'piloto.html')
@app.get('/platform')
def platform():return FileResponse(WEB/'platform.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/platform/control')
@app.get('/platform/console')
def commercial_dashboard():return FileResponse(WEB/'business_control.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/platform/licenses')
def license_dashboard():return FileResponse(WEB/'commercial_console.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/platform/plans')
def platform_plan_page():return FileResponse(WEB/'platform_plans.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/inventario')
def inventory_dashboard():return FileResponse(WEB/'inventario.html')
@app.get('/planes')
def commercial_page():return FileResponse(WEB/'planes.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/manifest.webmanifest')
def manifest():return FileResponse(WEB/'manifest.webmanifest')
@app.get('/instalar')
def install_page():return FileResponse(WEB/'instalar.html')
@app.get('/sin-conexion')
def offline_page():return FileResponse(WEB/'offline.html',headers={'Cache-Control':'no-cache'})
@app.get('/offline.js')
def offline_script():return FileResponse(WEB/'offline.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})
@app.get('/offline_store_v53.js')
def offline_store_v53():return FileResponse(WEB/'offline_store_v53.js',media_type='application/javascript',headers={'Cache-Control':'no-cache, must-revalidate'})
@app.get('/sw.js')
def worker():return FileResponse(WEB/'sw.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})
@app.get('/privacidad')
def privacy():return FileResponse(WEB/'privacidad.html')
@app.get('/terminos')
def terms():return FileResponse(WEB/'terminos.html')

def backup_once():
    mirror=os.getenv('MESA_BACKUP_MIRROR_DIR','').strip()
    return create_backup(DB, TRACK_KEY_FILE, MEDIA, BACKUPS,
                         retention=max(2,int(os.getenv('MESA_BACKUP_RETENTION','14'))),
                         mirror_dir=Path(mirror) if mirror else None)

def backup_loop():
    # La primera copia se realiza sin bloquear el arranque del piloto.
    # En producción ya se verifica una copia externa ANTES de abrir el servicio.
    if operating_mode()!='production':
        try: backup_once()
        except Exception as exc: print('Error de respaldo Mesa Lista:',exc,flush=True)
    while True:
        time.sleep(24*3600)
        try: backup_once()
        except Exception as exc: print('Error de respaldo Mesa Lista:',exc,flush=True)

@app.get('/api/platform/backups/status')
def backup_status(req:Request):
    platform_auth(req)
    state=BACKUPS/'backup_status.json'
    if not state.is_file():return {'status':'sin respaldo comprobado'}
    try:return {'status':'verificado',**json.loads(state.read_text(encoding='utf-8'))}
    except (ValueError,OSError):return {'status':'sin respaldo comprobado'}

@app.post('/api/platform/backups/run')
def backup_now(req:Request):
    platform_auth(req)
    try:
        return {'status':'verificado',**backup_once()}
    except (OSError,ValueError,sqlite3.Error,RuntimeError) as exc:
        fail(503,'No se pudo completar el respaldo: '+str(exc))

app.state.ws_connections=defaultdict(set)
app.state.ws_tokens={}
@app.on_event('startup')
def startup():
    # Un servicio comercial en Render nunca puede arrancar en modo piloto.
    # Si faltan los secretos de producción o el backup externo, fallar cerrado.
    if os.getenv('RENDER_SERVICE_ID') and operating_mode() != 'production':
        raise RuntimeError('KiosTap Render requiere MESA_PRODUCTION=1 y respaldo externo verificado')
    verify_production_config(DATA)
    if operating_mode() == 'production':
        from security_controls import verify_public_launch_prerequisites
        verify_public_launch_prerequisites(os.environ)
    if operating_mode()=='production':
        # No recibir pedidos si no existe prueba de que podremos recuperarlos.
        # Si S3 falla o las credenciales no funcionan, el despliegue falla aquí.
        result=backup_once()
        if result.get('remote',{}).get('status')!='verificado':
            raise RuntimeError('No se verificó el primer respaldo externo')
    if os.getenv('MESA_ENABLE_DAILY_BACKUPS','1')=='1':
        threading.Thread(target=backup_loop,daemon=True,name='mesa-daily-backup').start()

@app.get('/kiostap-logo-official-64.png')
def kiostap_official_logo():
    return FileResponse(WEB/'kiostap-logo-official-64.png',media_type='image/png',headers={'Cache-Control':'public, max-age=3600'})

@app.get('/kiostap-logo-symbol.jpg')
def official_brand_symbol():
    return FileResponse(WEB/'kiostap-logo-symbol.jpg',media_type='image/jpeg',headers={'Cache-Control':'public, max-age=3600'})

# One brand source for Safari, Home Screen and installable PWA.
# The official KiosTap PNG already ships with the repository. Generate the
# platform-required resolutions with Pillow, which is a pinned dependency.
@lru_cache(maxsize=18)
def kiostap_icon_asset(size:int, maskable:bool=False, format:str='PNG')->bytes:
    if size not in (32,48,180,192,256,512):
        raise HTTPException(404,'Ícono no disponible')
    with Image.open(WEB/'kiostap-logo-official-64.png') as source:
        brand=source.convert('RGBA')
    # Keep the entire trademark within a mint-safe background. Maskable icons
    # have a 68% safe area, so launchers cannot clip the logo.
    target=round(size*(0.68 if maskable else 0.89))
    brand=ImageOps.contain(brand,(target,target),method=Image.Resampling.LANCZOS)
    canvas=Image.new('RGBA',(size,size),(239,252,245,255))
    canvas.alpha_composite(brand,((size-brand.width)//2,(size-brand.height)//2))
    output=io.BytesIO()
    if format=='ICO':
        canvas.save(output,format='ICO',sizes=[(16,16),(32,32),(48,48)])
    else:
        canvas.save(output,format='PNG',optimize=True)
    return output.getvalue()

def _brand_icon_response(size:int, maskable:bool=False, fmt:str='PNG'):
    content=kiostap_icon_asset(size,maskable,fmt)
    return Response(content=content,
        media_type='image/x-icon' if fmt=='ICO' else 'image/png',
        headers={'Cache-Control':'public, max-age=3600'})

@app.get('/favicon.ico')
def kiostap_favicon():
    return _brand_icon_response(256,fmt='ICO')

@app.get('/apple-touch-icon.png')
def kiostap_apple_icon():
    return _brand_icon_response(180)

@app.get('/kiostap-icon-maskable-512.png')
def kiostap_maskable_icon():
    return _brand_icon_response(512,maskable=True)

@app.get('/kiostap-icon-{size}.png')
def kiostap_pwa_icon(size:int):
    return _brand_icon_response(size)

@app.get('/icon-{size}.png')
def icons(size:int):
    if size not in (192,512):fail(404,'No existe')
    # Old manifests may still be cached: return the correct brand there too.
    return _brand_icon_response(size)

# FlowPass se integra sin modificar rutas existentes de pedidos/caja/cocina.
from commercial_plans import attach_commercial_plans
(read_commercial_plan, require_flowpass_member, require_flowpass_tier,
 verify_flowpass_staff_add, assign_flowpass_staff, sync_flowpass_seats,
 verify_kiosk_staff_add,assign_kiosk_staff,sync_kiosk_seats) = attach_commercial_plans(
 app,connection,require_business,platform_auth,audit,now)
from feature_access import attach_feature_access
require_flowpass_license, flowpass_license_status = attach_feature_access(app,connection,require_business,platform_auth,audit,now)
from activation_codes import attach_activation_codes
attach_activation_codes(app,connection,require_business,platform_auth,audit,now)
from commercial_console import attach_commercial_console
attach_commercial_console(app,connection,platform_auth)
from flowpass_module import attach_flowpass
attach_flowpass(app,connection,require_flowpass_member,public_business,audit,now,TRACK_KEY,WEB,PUBLIC_BASE_URL,require_flowpass_license)

# Preview: only explicit local development may register the synthetic-only UI.
# Never expose this interface on Render or in MESA_PRODUCTION environments.
from flowpass_health_demo import attach_flowpass_health_demo
attach_flowpass_health_demo(
    app, require_login, WEB, mode=operating_mode(),
    flag=os.getenv('FLOWPASS_HEALTH_DEMO', '0'),
    hosted=bool(os.getenv('RENDER_SERVICE_ID') or os.getenv('RENDER_EXTERNAL_URL')),
    roster_json=os.getenv('FLOWPASS_HEALTH_DEMO_ACTORS_JSON', ''),
)

# FlowPass has a standalone till; never route it through KiosTap orders/shift.
from flowpass_finance import attach_flowpass_finance
attach_flowpass_finance(app,connection,require_flowpass_member,require_flowpass_license,audit,now,require_flowpass_tier)

from flowpass_appointments import attach_flowpass_appointments
attach_flowpass_appointments(app,connection,require_flowpass_member,require_flowpass_license,audit,now)

from flowpass_public_booking import attach_public_booking
attach_public_booking(app,connection,public_business,require_flowpass_license,audit,now,WEB)
from flowpass_reminders import attach_flowpass_reminders
attach_flowpass_reminders(app,connection,require_flowpass_member,require_flowpass_license,audit,now)

# v0.30: admin-only plan management routes
from plan_catalog_admin import attach_plan_management
attach_plan_management(app,connection,platform_auth)

# v0.32 - administrator-only finances, dossiers and alerts.
from business_control import attach_business_control
attach_business_control(app, connection, platform_auth, audit, now)

attach_restaurant(app,connection,require_business,public_business,audit,now,order_json,snapshot_lines,OrderLine,send_live,TRACK_KEY,BUSINESS_TIMEZONE,WEB)
attach_qr_settings(app,connection,require_business,audit)
attach_finance(app,connection,require_business,audit,now,BUSINESS_TIMEZONE,TRACK_KEY)
attach_operational_print(app,connection,require_business,employee_sections,order_json,WEB)

@app.get("/restaurant_ui.js")
def restaurant_ui():return FileResponse(WEB/"restaurant_ui.js",media_type="application/javascript")


import sys as _sys
from service_workflow import attach as attach_service_workflow
attach_service_workflow(_sys.modules[__name__])
)
class ChangeStatus(BaseModel):
    expected_revision:int|None=Field(default=None,ge=0)
    status:str=Field(pattern='^(paid|ready|delivered|cancelled)$')
    received_cents:int|None=Field(default=None,ge=0,le=100000000)
class FullCashRefund(BaseModel):
    reason:str=Field(min_length=8,max_length=200)
class StaffData(BaseModel):
    assign_flowpass:bool=False
    name:str=Field(min_length=2,max_length=100)
    email:str=Field(min_length=6,max_length=254)
    password:str=Field(min_length=12,max_length=128)
    role:str=Field(pattern='^(cashier|kitchen|waiter)$')
    modules:list[str]|None=Field(default=None,max_length=8)
class StaffModulesUpdate(BaseModel):
    modules:list[str]=Field(default_factory=list,max_length=8)
class BrandData(BaseModel):
    name:str=Field(min_length=2,max_length=100)
    color:str=Field(pattern=r'^#[0-9a-fA-F]{6}$')
class PlatformUpdate(BaseModel): active:bool; subscription:str=Field(pattern='^(trial|active|past_due|cancelled|flowpass_only)$')

@app.post('/api/register',status_code=201)
def register(data:Register, response:Response, request:Request):
    # En producción el alta de negocios requiere un administrador o un flujo de invitación.
    if os.getenv('MESA_ENABLE_PUBLIC_REGISTRATION', '0' if operating_mode() == 'production' else '1') != '1':
        fail(403, 'El registro público está desactivado. Solicita una invitación.')
    if operating_mode() == 'production' and (not data.accept_terms or not data.acknowledge_privacy):
        fail(422,'Debes aceptar los términos y confirmar la lectura del aviso de privacidad')
    email=data.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):fail(400,'Correo inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone():fail(409,'Correo ya registrado')
        if con.execute('SELECT id FROM businesses WHERE slug=?',(data.slug,)).fetchone():fail(409,'Este enlace de negocio ya existe')
        user_id,bid=tid(),tid()
        con.execute('INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)',(user_id,email,data.name.strip(),new_hash(data.password)))
        con.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',(bid,data.slug,data.business_name.strip(),now()))
        con.execute("INSERT INTO memberships VALUES(?,?, 'owner', 1)",(bid,user_id))
        if data.accept_terms and data.acknowledge_privacy:
            con.execute('INSERT INTO legal_acceptances VALUES(?,?,?,?,?,?)',
              (tid(),user_id,TERMS_VERSION,PRIVACY_VERSION,now(),'business_registration'))
        templates={
            'cafe':[('Café americano','Bebidas',4500),('Cappuccino','Bebidas',6500),('Latte de vainilla','Bebidas',7500),('Croissant','Desayunos',6800),('Panqué de limón','Postres',4800)],
            'tacos':[('Taco al pastor','Tacos',2800),('Taco de bistec','Tacos',3500),('Quesadilla','Antojitos',5500),('Agua de horchata','Bebidas',3500),('Refresco','Bebidas',2800)]
        }
        for title,category,price in templates.get(data.template,[]):
            con.execute('INSERT INTO products(id,business_id,name,category,description,price_cents,available,extras,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                (tid(),bid,title,category,'Precio ilustrativo. Modifícalo antes de usar el menú.',price,1,'[]',now()))
        audit(con,bid,user_id,'business_created',{'template':data.template})
        token=secrets.token_urlsafe(36)
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at,mfa_verified) VALUES(?,?,?,0)',(digest(token),user_id,int(time.time())+12*3600))
    set_session_cookies(response,request,token)
    return {'token': ('cookie-session' if request.headers.get('X-KiosTap-Cookie-Auth') == '1' or operating_mode() == 'production' else token), 'business_id':bid}

@app.post('/api/login')
def login(data:Login, response:Response, request:Request):
    # Password + one-time TOTP. Authenticate in a write transaction so a TOTP
    # counter cannot be used twice by concurrent requests.
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        user=con.execute('SELECT * FROM users WHERE email=? AND active=1',(data.email.strip().lower(),)).fetchone()
        if not user or not check_hash(data.password,user['password_hash']):fail(401,'Credenciales incorrectas')
        verified=0
        if user['is_platform_admin']:
            row=con.execute('SELECT 1 FROM platform_mfa WHERE user_id=?',(user['id'],)).fetchone()
            if not row and operating_mode()=='production':
                fail(403,'MFA obligatorio: configura la cuenta desde Terminal antes de operar')
            if row:
                from admin_mfa import encryption_key,validate_and_consume
                key=encryption_key(TRACK_KEY,operating_mode()=='production')
                if not validate_and_consume(con,user['id'],data.otp,key):
                    fail(401,'Credenciales o código de autenticación incorrectos')
                verified=1
        token=secrets.token_urlsafe(36)
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at,mfa_verified) VALUES(?,?,?,?)',
                    (digest(token),user['id'],int(time.time())+12*3600,verified))
        con.execute('DELETE FROM sessions WHERE expires_at<?',(int(time.time()),))
    set_session_cookies(response,request,token)
    return {'token': ('cookie-session' if request.headers.get('X-KiosTap-Cookie-Auth') == '1' or operating_mode() == 'production' else token)}

@app.post('/api/logout')
def logout(req:Request, response:Response):
    u=require_login(req)
    token=session_token(req)
    with connection() as con:
        con.execute('DELETE FROM sessions WHERE user_id=? AND token_hash=?',(u['id'],digest(token)))
    clear_session_cookies(response)
    return {'ok':True}

@app.post('/api/account/change-password')
def change_own_password(req:Request,data:ChangePassword):
    u=require_login(req)
    with connection() as con:
        row=con.execute('SELECT password_hash FROM users WHERE id=?',(u['id'],)).fetchone()
        if not row or not check_hash(data.current_password,row['password_hash']):fail(403,'Contraseña actual incorrecta')
        con.execute('UPDATE users SET password_hash=? WHERE id=?',(new_hash(data.new_password),u['id']))
        token=session_token(req)
        con.execute('DELETE FROM sessions WHERE user_id=? AND token_hash!=?',(u['id'],digest(token)))
    return {'ok':True}

TERMS_VERSION = '2026-10-draft-01'
PRIVACY_VERSION = '2026-10-draft-01'
class LegalAcceptance(BaseModel):
    accept_terms:bool
    acknowledge_privacy:bool

@app.get('/api/legal/status')
def legal_status(req:Request):
    user=require_login(req)
    with connection() as con:
        last=con.execute('SELECT terms_version,privacy_version,recorded_at FROM legal_acceptances WHERE user_id=? ORDER BY recorded_at DESC LIMIT 1',(user['id'],)).fetchone()
    return {'terms_version':TERMS_VERSION,'privacy_version':PRIVACY_VERSION,
            'accepted':bool(last and last['terms_version']==TERMS_VERSION and last['privacy_version']==PRIVACY_VERSION),
            'recorded_at':last['recorded_at'] if last else None}

@app.post('/api/legal/accept')
def legal_accept(req:Request,data:LegalAcceptance):
    user=require_login(req)
    if not data.accept_terms or not data.acknowledge_privacy:
        fail(422,'Se requiere confirmación expresa')
    with connection() as con:
        con.execute('INSERT INTO legal_acceptances VALUES(?,?,?,?,?,?)',
            (tid(),user['id'],TERMS_VERSION,PRIVACY_VERSION,now(),'authenticated_account'))
    return {'ok':True,'terms_version':TERMS_VERSION,'privacy_version':PRIVACY_VERSION}

@app.get('/api/me')
def me(req:Request):
    user=require_login(req)
    with connection() as con:
        if user.get('is_platform_admin'):
            rows=con.execute("SELECT id,slug,name,color,logo,hero_image,'owner' AS role FROM businesses ORDER BY name").fetchall()
        else:
            rows=con.execute(f'SELECT b.id,b.slug,b.name,b.color,b.logo,b.hero_image,{ROLE_SQL} AS role FROM memberships m JOIN businesses b ON b.id=m.business_id WHERE m.user_id=? AND m.active=1 AND b.active=1 ORDER BY b.name',(user['id'],)).fetchall()
    return {'user':user,'businesses':[serialize(r) for r in rows]}

@app.get('/api/businesses/{bid}/modules')
def business_modules(bid: str, req: Request):
    """Read-only central module status for onboarding; not a security substitute."""
    user,member=require_business(req, bid)
    with connection() as con:
        nav=employee_sections(con,bid,user['id'],member['role'])
        if user.get('is_platform_admin'):nav.append('platform')
        if member['role']!='owner':
            commercial_seat=con.execute('SELECT 1 FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone()
            if commercial_seat:
                seat=con.execute('SELECT enabled FROM kiosk_staff_seats WHERE business_id=? AND user_id=?',(bid,user['id'])).fetchone()
                if not seat or not seat['enabled']:nav=[]
        b = con.execute('SELECT active, subscription FROM businesses WHERE id=?',(bid,)).fetchone()
        ent = con.execute("SELECT status,paid_until FROM feature_entitlements WHERE business_id=? AND feature='flowpass'",(bid,)).fetchone()
    from feature_access import licensed
    orders_ok = bool(b['active']) and b['subscription'] not in ('flowpass_only','past_due','cancelled')
    if os.getenv('MESA_PRODUCTION','0')=='1' and os.getenv('MESA_ALLOW_LEGACY_ORDERS','0')!='1':
        orders_ok=False
    flow_ok = licensed(ent['status'] if ent else None,ent['paid_until'] if ent else None,bool(b['active']))
    status = ('active' if flow_ok else 'suspended' if not b['active'] else
              'revoked' if ent and ent['status']=='revoked' else
              'expired' if ent and ent['status']=='active' else 'not_subscribed')
    plan=read_commercial_plan(bid)
    if plan['plan'] is not None:
        orders_ok=plan['orders'];flow_ok=plan['flowpass'];status=plan['status']
        return {'business_id':bid,'orders':{'enabled':orders_ok,'subscription':plan['plan']},
                'flowpass':{'enabled':flow_ok,'status':status,'paid_until':plan['paid_until'],
                            'tier':plan['flowpass_tier'],'employee_limit':plan['employee_limit']},
                'plan':plan,'can_redeem':True,'navigation':nav}
    return {'business_id':bid,'orders':{'enabled':orders_ok,'subscription':b['subscription']},
            'flowpass':{'enabled':flow_ok,'status':status,'paid_until':ent['paid_until'] if ent else None},
            'can_redeem':True,'navigation':nav}


_MENU_VISION_RECENT = defaultdict(deque)
_MENU_VISION_LOCK = threading.Lock()

@app.get('/api/businesses/{bid}/products/visual-capabilities')
def visual_menu_capabilities(req:Request,bid:str):
    require_business(req,bid,('owner',))
    return {'visual_enabled':vision_enabled(),
            'pdf_text_enabled':True,'max_pages':MAX_VISUAL_PAGES,
            'max_size_mb':6,'requires_consent':True}

@app.post('/api/businesses/{bid}/products/visual-preview')
async def menu_visual_preview(req:Request,bid:str,
                              file:UploadFile=File(...),
                              consent:bool=Form(default=False)):
    """Analyze only; owner reviews and edits before explicit bulk import."""
    actor,_=require_business(req,bid,('owner',))
    if not consent:fail(422,'Confirma el aviso de privacidad antes de analizar el archivo')
    raw=await file.read(MAX_VISUAL_BYTES+1)
    if len(raw)>MAX_VISUAL_BYTES:fail(413,'La foto o PDF supera 6 MB')
    try:
        checked=await asyncio.wait_for(asyncio.to_thread(
            validate_visual_file,file.filename or '',raw),timeout=20)
    except VisualMenuError as exc:
        fail(exc.status,str(exc))
    except asyncio.TimeoutError:
        fail(408,'El archivo tardó demasiado en procesarse')
    # Bound potential third-party charges and reject repeated button taps.
    now_tick=time.monotonic()
    with _MENU_VISION_LOCK:
        attempts=_MENU_VISION_RECENT[(actor['id'],bid)]
        while attempts and attempts[0]<now_tick-600:
            attempts.popleft()
        if len(attempts)>=4:
            fail(429,'Máximo cuatro análisis en diez minutos; inténtalo más tarde')
        attempts.append(now_tick)
    try:
        extracted,engine=await asyncio.wait_for(asyncio.to_thread(
            extract_visual_menu,checked),timeout=55)
    except VisualMenuError as exc:
        fail(exc.status,str(exc))
    except asyncio.TimeoutError:
        fail(504,'El análisis visual tardó demasiado; intenta con una imagen más pequeña')
    except Exception:
        fail(502,'No se pudo completar el reconocimiento del menú')
    with connection() as con:
        existing={(menu_product_key(row['name']),menu_product_key(row['category']))
                  for row in con.execute('SELECT name,category FROM products WHERE business_id=?',(bid,))}
    try:
        preview=normalize_extracted_rows(extracted,existing)
    except VisualMenuError as exc:
        fail(exc.status,str(exc))
    return {**preview,'engine':engine,'external_ai_used':engine=='ai_vision',
            'saved':False}

@app.post('/api/businesses/{bid}/products/import-preview')
async def menu_import_preview(req:Request,bid:str,
                              file:UploadFile|None=File(default=None),
                              text:str=Form(default='',max_length=60000)):
    """Read-only preview. Explicit confirmation is REQUIRED before any insertion."""
    require_business(req,bid,('owner',))
    if file and file.filename:
        content=await file.read(MAX_MENU_FILE_BYTES+1)
        try:
            parsed,errors=parse_menu_import(filename=file.filename,raw=content,pasted_text=text)
        except MenuImportError as exc:
            fail(400,str(exc))
    else:
        try:
            parsed,errors=parse_menu_import(pasted_text=text)
        except MenuImportError as exc:
            fail(400,str(exc))
    with connection() as con:
        existing={(menu_product_key(row['name']),menu_product_key(row['category']))
                  for row in con.execute('SELECT name,category FROM products WHERE business_id=?',(bid,))}
    seen=set()
    ready,rows=[],[]
    for item in parsed:
        identity=(menu_product_key(item['name']),menu_product_key(item['category']))
        duplicate=identity in existing or identity in seen
        if duplicate:
            state='duplicate';reason='Ya existe en el negocio o se repite en el archivo'
        else:
            state='ready';reason=''
            ready.append({k:v for k,v in item.items() if k!='line'})
        seen.add(identity)
        rows.append({**item,'status':state,'message':reason})
    rows.extend({'line':e['line'],'name':e['name'],'status':'error','message':e['message']} for e in errors)
    rows.sort(key=lambda row: row['line'])
    return {'rows':rows,'products':ready,'ready_count':len(ready),
            'duplicate_count':sum(row['status']=='duplicate' for row in rows),
            'error_count':len(errors),'total':len(rows),
            'limit':200}

@app.post('/api/businesses/{bid}/products/import',status_code=201)
def menu_import_commit(req:Request,bid:str,data:BulkMenuRequest):
    """Atomic per-business insert. Existing products are never overwritten."""
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        existing={(menu_product_key(row['name']),menu_product_key(row['category']))
                  for row in con.execute('SELECT name,category FROM products WHERE business_id=?',(bid,))}
        added,skipped=[],0
        for item in data.products:
            name=item.name.strip();category=item.category.strip()
            if not name or not category:fail(422,'Nombre y categoría obligatorios')
            identity=(menu_product_key(name),menu_product_key(category))
            if identity in existing:
                skipped+=1
                continue
            pid=tid()
            con.execute('INSERT INTO products(id,business_id,name,category,description,price_cents,available,extras,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
                        (pid,bid,name,category,item.description.strip(),item.price_cents,int(item.available),'[]',now()))
            existing.add(identity)
            added.append({'id':pid,'name':name})
        audit(con,bid,actor['id'],'menu_bulk_import',
              {'created':len(added),'skipped_duplicate':skipped,'submitted':len(data.products)})
    return {'created':len(added),'skipped_duplicate':skipped,'submitted':len(data.products)}

@app.get('/api/businesses/{bid}/products')
def products(req:Request,bid:str):
    require_business(req,bid)
    with connection() as con:
        rows=con.execute('SELECT * FROM products WHERE business_id=? ORDER BY category,name',(bid,)).fetchall()
    return {'products':[read_product(p) for p in rows]}

@app.post('/api/businesses/{bid}/products',status_code=201)
def save_product(req:Request,bid:str,data:ProductData):
    actor,_=require_business(req,bid,('owner',))
    cleaned=[]
    for e in data.extras:
        title=str(e.get('name','')).strip()[:80];price=e.get('price_cents',0)
        if not title or type(price)!=int or not 0<=price<=500000: fail(400,'Extra inválido')
        cleaned.append({'id':tid(),'name':title,'price_cents':price})
    pid=tid()
    with connection() as con:
        con.execute('INSERT INTO products(id,business_id,name,category,description,price_cents,available,extras,updated_at) VALUES (?,?,?,?,?,?,?,?,?)',
            (pid,bid,data.name.strip(),data.category.strip(),data.description.strip(),data.price_cents,int(data.available),json.dumps(cleaned),now()))
        audit(con,bid,actor['id'],'product_created',{'product_id':pid,'name':data.name,'price_cents':data.price_cents})
    return {'id':pid}

@app.put('/api/businesses/{bid}/products/{pid}')
def edit_product(req:Request,bid:str,pid:str,data:ProductData):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        old=con.execute('SELECT * FROM products WHERE id=? AND business_id=?',(pid,bid)).fetchone()
        if not old:fail(404,'Producto inexistente')
        extras=[]
        for e in data.extras:
            title=str(e.get('name','')).strip()[:80];price=e.get('price_cents',0)
            if not title or type(price)!=int or not 0<=price<=500000:fail(400,'Extra inválido')
            extra_id=str(e.get('id') or tid())
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',extra_id):fail(422,'Identificador de extra inválido')
            if any(x['id']==extra_id for x in extras):fail(422,'Identificador de extra duplicado')
            extras.append({'id':extra_id, 'name':title,'price_cents':price})
        con.execute('UPDATE products SET name=?,category=?,description=?,price_cents=?,available=?,extras=?,updated_at=? WHERE id=? AND business_id=?',
            (data.name.strip(),data.category.strip(),data.description.strip(),data.price_cents,int(data.available),json.dumps(extras),now(),pid,bid))
        audit(con,bid,actor['id'],'product_updated',{'product_id':pid,'old_price_cents':old['price_cents'],'new_price_cents':data.price_cents})
    return {'ok':True}

@app.post('/api/businesses/{bid}/products/{pid}/photo')
async def upload_photo(req:Request,bid:str,pid:str,file:UploadFile=File(...)):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        if not con.execute('SELECT 1 FROM products WHERE business_id=? AND id=?',(bid,pid)).fetchone():fail(404,'Producto inexistente')
    data=await file.read(3*1024*1024+1)
    if len(data)>3*1024*1024:fail(413,'La imagen supera 3 MB')
    try:
        im=Image.open(io.BytesIO(data));im.verify()
        im=Image.open(io.BytesIO(data));
        if im.format not in ('PNG','JPEG','WEBP'):fail(400,'Imagen no permitida')
        im.thumbnail((900,900))
        if im.mode not in ('RGB','RGBA'):im=im.convert('RGB')
        dest=MEDIA/bid;dest.mkdir(parents=True,exist_ok=True)
        filename=tid()+'.webp'
        im.save(dest/filename,'WEBP',quality=82,method=5)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):fail(400,'Imagen inválida')
    uri='/uploads/'+bid+'/'+filename
    with connection() as con:
        con.execute('UPDATE products SET photo=?,updated_at=? WHERE business_id=? AND id=?',(uri,now(),bid,pid))
        audit(con,bid,actor['id'],'photo_updated',{'product_id':pid})
    return {'url':uri}

def snapshot_lines(con,bid,lines):
    items=[];total=0
    for line in lines:
        product=con.execute('SELECT * FROM products WHERE id=? AND business_id=? AND available=1',(line.product_id,bid)).fetchone()
        if not product:fail(400,'Hay un producto agotado o ajeno al negocio')
        extras=json.loads(product['extras'])
        selected=[]
        if len(set(line.extra_ids))!=len(line.extra_ids):fail(400,'Extra duplicado')
        for exid in line.extra_ids:
            extra=next((e for e in extras if e['id']==exid),None)
            if not extra:fail(400,'Extra no disponible')
            selected.append({'id':extra['id'],'name':extra['name'],'price_cents':extra['price_cents']})
        unit=product['price_cents']+sum(e['price_cents'] for e in selected)
        sub=unit*line.quantity
        if sub>100000000 or total+sub>100000000:fail(400,'Pedido supera el límite permitido')
        total+=sub
        items.append({'name':product['name'],'product_id':product['id'],'photo':product['photo'],
                      'price_cents':product['price_cents'],'quantity':line.quantity,
                      'extras':selected,'note':line.note,'subtotal_cents':sub})
    return items,total

def websocket_authorized(token,bid):
    """Revalidar acceso también después de un cambio de clave o suspensión."""
    with connection() as con:
        member=con.execute("""SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id JOIN businesses b ON b.id=?
          WHERE s.token_hash=? AND s.expires_at>? AND u.active=1 AND b.subscription!='flowpass_only'
          AND (u.is_platform_admin=1 OR (b.active=1 AND EXISTS
          (SELECT 1 FROM memberships m WHERE m.user_id=u.id AND m.business_id=b.id AND m.active=1
            AND (m.role='owner' OR NOT EXISTS (SELECT 1 FROM commercial_licenses cl WHERE cl.business_id=b.id)
                 OR EXISTS (SELECT 1 FROM kiosk_staff_seats k WHERE k.business_id=b.id AND k.user_id=u.id AND k.enabled=1)))))""",
          (bid,digest(token),int(time.time()))).fetchone()
    if member:
        with connection() as con:
            current=con.execute(f'''SELECT u.id,u.is_platform_admin,{ROLE_SQL} AS role FROM sessions s
              JOIN users u ON u.id=s.user_id
              LEFT JOIN memberships m ON m.business_id=? AND m.user_id=u.id AND m.active=1
              WHERE s.token_hash=?''',(bid,digest(token))).fetchone()
            if current and not current['is_platform_admin'] and current['role']!='owner':
                if not (set(employee_sections(con,bid,current['id'],current['role'])) & EMPLOYEE_ORDER_SECTIONS):
                    return False
        with connection() as con:
            admin=con.execute('''SELECT u.id,s.mfa_verified FROM sessions s JOIN users u ON u.id=s.user_id
               WHERE s.token_hash=? AND u.is_platform_admin=1''',(digest(token),)).fetchone()
            if admin:
                has_mfa=con.execute('SELECT 1 FROM platform_mfa WHERE user_id=?',(admin['id'],)).fetchone()
                if (has_mfa or operating_mode()=='production') and not admin['mfa_verified']:
                    return False
            row=con.execute('SELECT plan,status,paid_until FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone() if con.execute("SELECT name FROM sqlite_master WHERE name='commercial_licenses'").fetchone() else None
        if not row and os.getenv('MESA_PRODUCTION','0')=='1' and os.getenv('MESA_ALLOW_LEGACY_ORDERS','0')!='1':
            return False
        if row:
            from commercial_plans import PLANS
            from feature_access import paid_until_utc,utc_now
            expire=paid_until_utc(row['paid_until'])
            return bool(row['status']=='active' and expire and expire>utc_now() and PLANS[row['plan']]['orders'])
    return bool(member)

async def send_live(bid,event,payload=None):
    data=json.dumps({'type':event,'business_id':bid,'payload':payload or {},'ts':now()})
    for ws in list(app.state.ws_connections.get(bid,set())):
        token=app.state.ws_tokens.get(ws)
        if not token or not websocket_authorized(token,bid):
            app.state.ws_connections[bid].discard(ws)
            app.state.ws_tokens.pop(ws,None)
            try:await ws.close(code=1008)
            except Exception:pass
            continue
        try:await ws.send_text(data)
        except Exception:app.state.ws_connections[bid].discard(ws)

async def create_order(bid,data,public=False,device_hash=None,ip_hash=None, actor_id=None):
    token=hmac.new(TRACK_KEY, (bid+":"+data.client_key).encode(), hashlib.sha256).hexdigest() if public else None
    request_hash=order_request_fingerprint(data, TRACK_KEY)
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        expire_pending(con,bid)
        old=con.execute('SELECT * FROM orders WHERE business_id=? AND client_key=?',(bid,data.client_key)).fetchone()
        if old:
            if public and old['device_hash'] != device_hash:
                fail(409,'Pedido repetido desde otro dispositivo')
            # Las claves solo permiten reintentos del MISMO contenido. No aceptar cambios
            # silenciosamente: para modificar un pedido se requiere otro flujo autorizado.
            # Pedidos anteriores a v0.45 no poseen huella: preservar su comportamiento
            # histórico sin sobrescribirlos ni intentar reconstruir datos ya modificados.
            if old['request_hash'] is not None and not hmac.compare_digest(old['request_hash'],request_hash):
                fail(409,'Esta clave ya corresponde a otro pedido. Revisa el pedido existente antes de enviar uno nuevo.')
            if public:
                return {'order':order_json(old),'tracking_token':token}
            return {'order':order_json(old)}
        if public:
            cap=con.execute("SELECT COUNT(*) FROM orders WHERE business_id=? AND public_order=1 AND device_hash=? AND status='pending'",(bid,device_hash)).fetchone()[0]
            ipcap=con.execute("SELECT COUNT(*) FROM orders WHERE business_id=? AND public_order=1 AND ip_hash=? AND status='pending'",(bid,ip_hash)).fetchone()[0]
            if cap>=3 or ipcap>=20:fail(429,'Hay demasiados pedidos sin pagar desde este dispositivo o red')
        table=resolve_table(con,bid,data.table_id,data.mode)
        qr_mode='pay_first'
        if public:
            preference=con.execute('SELECT payment_mode FROM kt_finance_settings WHERE business_id=?',(bid,)).fetchone()
            if preference:
                mode=preference['payment_mode']
                if data.payment_timing is not None and mode!='flexible' and data.payment_timing!=mode:
                    # For takeout, configured 'after' always falls back to prepayment.
                    if not (mode=='after' and (not table or data.mode!='here') and data.payment_timing=='before'):
                        fail(422,'La forma de pago cambió; actualiza el menú')
                if mode=='flexible':
                    if data.payment_timing is None:
                        fail(422,'Elige cuándo pagar y confirma de nuevo')
                    chosen=data.payment_timing
                else:
                    chosen=mode
                if not table or data.mode!='here':
                    if data.payment_timing=='after':
                        fail(422,'Pagar después solo está disponible para mesas identificadas')
                    chosen='before'
                qr_mode='staff_approval' if chosen=='after' else 'pay_first'
            else:
                # Unconfigured businesses keep their existing QR mode unchanged.
                settings=con.execute('SELECT qr_mode FROM businesses WHERE id=?',(bid,)).fetchone()
                if table and data.mode=='here' and settings and settings['qr_mode']=='staff_approval':
                    qr_mode='staff_approval'
                if data.payment_timing is not None and data.payment_timing!=('after' if qr_mode=='staff_approval' else 'before'):
                    fail(422,'La configuración de pago cambió; actualiza el menú')
        items,total=snapshot_lines(con,bid,data.lines)
        if data.expected_total_cents is not None and data.expected_total_cents!=total:
            fail(422,'Los precios cambiaron. Actualiza los precios del carrito y revisa el total antes de enviar.')
        business_day=datetime.now(BUSINESS_TIMEZONE).strftime('%Y-%m-%d')
        folio=con.execute('SELECT COALESCE(MAX(folio),0)+1 FROM orders WHERE business_id=? AND business_day=?',(bid,business_day)).fetchone()[0]
        oid=tid();ts=now()
        con.execute('INSERT INTO orders(id,business_id,folio,business_day,status,items,total_cents,mode,customer,public_order,device_hash,ip_hash,tracking_hash,client_key,created_at,updated_at,request_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (oid,bid,folio,business_day,'pending',json.dumps(items,ensure_ascii=False),total,data.mode,data.customer.strip(),int(public),device_hash,ip_hash,digest(token) if token else None,data.client_key,ts,ts,request_hash))
        con.execute('UPDATE orders SET table_id=?,table_name=?,qr_mode=? WHERE id=?',(table['id'] if table else None,table['name'] if table else None,qr_mode,oid))
        audit(con,bid,None if public else actor_id,'order_created',{'public':public,'total_cents':total,'qr_mode':qr_mode},oid)
        order=order_json(con.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())
    await send_live(bid,'order_created',{'id':oid,'folio':folio,'status':'pending'})
    return {'order':order, 'tracking_token':token} if public else {'order':order}

@app.get('/api/businesses/{bid}/connections')
def connections(req:Request,bid:str):
    # Solo el personal autorizado de ESTE establecimiento puede consultar cuántas
    # pantallas están conectadas. No se exponen identidades ni tokens.
    require_business(req,bid)
    return {'business_id':bid,'online':len(app.state.ws_connections.get(bid,set()))}

@app.get('/api/businesses/{bid}/orders')
def get_orders(req:Request,bid:str):
    require_business(req,bid)
    with connection() as con:
        con.execute('BEGIN IMMEDIATE');expire_pending(con,bid)
        # Keep the recent history window AND every unfinished, non-refunded order.
        # Otherwise an older paid order disappears from kitchen after 250 new orders.
        rows=con.execute('''SELECT * FROM orders WHERE business_id=? AND (
          (status IN ('pending','paid','ready') AND refunded_at IS NULL AND split_at IS NULL)
          OR id IN (SELECT id FROM orders WHERE business_id=? ORDER BY created_at DESC,id DESC LIMIT 250)
        ) ORDER BY created_at DESC,id DESC''',(bid,bid)).fetchall()
    return {'orders':[order_json(o) for o in rows]}

@app.post('/api/businesses/{bid}/orders')
async def staff_order(req:Request,bid:str,data:OrderData):
    user,member=require_business(req,bid,('owner','waiter'))
    if member['role']=='waiter':
        with connection() as con:
            if 'orders' not in employee_sections(con,bid,user['id'],member['role']):fail(403,'No tienes permiso para tomar pedidos')
    return await create_order(bid,data,actor_id=user['id'])

@app.get('/api/businesses/{bid}/orders/by-client-key/{client_key}')
def locate_order(req:Request,bid:str,client_key:str):
    # Para resolver envíos inciertos, no para buscar datos de otro establecimiento.
    require_business(req,bid,('owner','waiter'))
    if not 12 <= len(client_key) <= 80:fail(400,'Clave de pedido inválida')
    with connection() as con:
        row=con.execute('SELECT * FROM orders WHERE business_id=? AND client_key=? AND public_order=0',(bid,client_key)).fetchone()
    return {'found':bool(row),'order':order_json(row) if row else None}

@app.post('/api/businesses/{bid}/orders/{oid}/status')
async def change_status(req:Request,bid:str,oid:str,data:ChangeStatus):
    actor,member=require_business(req,bid)
    if member['role']!='owner':
        with connection() as con:
            visible=employee_sections(con,bid,actor['id'],member['role'])
        needed='cashier' if data.status=='paid' else 'kitchen' if data.status in ('ready','delivered') else None
        if needed and needed not in visible:fail(403,'El dueño no te ha autorizado para esta operación')
    # Los cobros ya asentados no pueden anularse sin registrar una devolución.
    # En esta candidata aún no existe flujo de devolución: bloquear el cambio
    # impide que el reporte deje de contar la venta mientras Caja conserva el ingreso.
    allowed={'pending':{'paid':['owner','cashier'],'cancelled':['owner']},
             'paid':{'ready':['owner','kitchen']},
             'ready':{'delivered':['owner','kitchen']}}
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        order=con.execute('SELECT * FROM orders WHERE business_id=? AND id=?',(bid,oid)).fetchone()
        if not order:fail(404,'Pedido no encontrado')
        if order['service_managed']:fail(409,'Continúa este pedido desde Servicio y cobros')
        if data.expected_revision is not None and order['revision']!=data.expected_revision:fail(409,'El pedido cambió. Actualiza antes de cobrar o cambiar su estado')
        if order['refunded_at']:fail(409,'Este pedido ya fue devuelto')
        if member['role'] not in allowed.get(order['status'],{}).get(data.status,[]):fail(409,'Cambio no permitido o sin permisos')
        if data.status=='paid' and data.received_cents is None:
            fail(400,'Para registrar un cobro en efectivo debes indicar el importe recibido')
        if data.status=='paid' and data.received_cents<order['total_cents']:
            fail(400,'Dinero recibido insuficiente')
        if data.status=='paid' and not con.execute('SELECT 1 FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone():fail(409,'Debes abrir turno de caja antes de cobrar')
        ts=now();column={'paid':'paid_at','ready':'ready_at','delivered':'delivered_at'}.get(data.status)
        con.execute('UPDATE orders SET status=?,updated_at=?,revision=revision+1'+((','+column+'=?') if column else '')+' WHERE id=? AND business_id=?',
                    ((data.status,ts,ts,oid,bid) if column else (data.status,ts,oid,bid)))
        if data.status=='paid':
            # Atomic with changing order status and cash ledger; no partial payments/stock.
            try: settle_inventory(con,bid,oid,json.loads(order['items']),actor['id'],ts)
            except ValueError as exc:fail(409,str(exc))
            shift=con.execute('SELECT id FROM shifts WHERE business_id=? AND closed_at IS NULL ORDER BY opened_at DESC LIMIT 1',(bid,)).fetchone()
            # Solo queda una venta en Caja por pedido y transición válida.
            con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',
                        (tid(),shift['id'],bid,actor['id'],'sale',order['total_cents'],
                         json.dumps({'received':data.received_cents,'change':data.received_cents-order['total_cents']}),ts,oid))
        audit(con,bid,actor['id'],'status_changed',{'from':order['status'],'to':data.status,'received_cents':data.received_cents},oid)
    await send_live(bid,'status_changed',{'id':oid,'status':data.status,'folio':order['folio']})
    return {'ok':True,'status':data.status,'change_cents':(data.received_cents-order['total_cents']) if data.status=='paid' and data.received_cents is not None else 0}

@app.post('/api/businesses/{bid}/orders/{oid}/refund')
async def full_cash_refund(req:Request,bid:str,oid:str,data:FullCashRefund):
    # Devolución TOTAL en efectivo. Solo la persona dueña o administrador general.
    actor,_=require_business(req,bid,('owner',))
    reason=data.reason.strip()
    if len(reason)<8:fail(400,'Indica un motivo de al menos 8 caracteres')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        order=con.execute('SELECT * FROM orders WHERE business_id=? AND id=?',(bid,oid)).fetchone()
        if not order:fail(404,'Pedido no encontrado')
        if con.execute('SELECT 1 FROM restaurant_payments WHERE business_id=? AND order_id=?',(bid,oid)).fetchone():fail(409,'Devuelve cada cobro desde Servicio y cobros, por su método original')
        if order['refunded_at']:fail(409,'La devolución ya fue registrada')
        if order['status'] not in ('paid','ready','delivered') or not order['paid_at']:
            fail(409,'Solo se devuelven pedidos cobrados')
        shift=con.execute('SELECT id,opening_cents FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()
        if not shift:fail(409,'Abre un turno de caja antes de devolver efectivo')
        moves=con.execute('SELECT kind,amount_cents FROM cash_events WHERE shift_id=?',(shift['id'],)).fetchall()
        balance=shift['opening_cents']+sum(m['amount_cents']*(1 if m['kind'] in ('in','sale') else -1) for m in moves)
        if balance<order['total_cents']:
            fail(409,'El turno no dispone de efectivo suficiente para la devolución')
        timestamp=now()
        con.execute('UPDATE orders SET refunded_at=?,refund_reason=?,updated_at=? WHERE business_id=? AND id=? AND refunded_at IS NULL',
                    (timestamp,reason,timestamp,bid,oid))
        con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',
                    (tid(),shift['id'],bid,actor['id'],'refund',order['total_cents'],reason,timestamp,oid))
        audit(con,bid,actor['id'],'cash_refund',{'amount_cents':order['total_cents'],'reason':reason,'shift_id':shift['id']},oid)
    await send_live(bid,'status_changed',{'id':oid,'status':'refunded','folio':order['folio']})
    return {'ok':True,'status':'refunded','refund_cents':order['total_cents'],'refunded_at':timestamp}

@app.get('/api/public/{slug}')
def public_menu(slug:str,req:Request):
    b=public_business(slug)
    with connection() as con:
        p=con.execute('SELECT * FROM products WHERE business_id=? AND available=1 ORDER BY category,name',(b['id'],)).fetchall()
    with connection() as con:
        pref=con.execute('SELECT payment_mode FROM kt_finance_settings WHERE business_id=?',(b['id'],)).fetchone()
    effective_payment=pref['payment_mode'] if pref else ('after' if b.get('qr_mode')=='staff_approval' else 'before')
    response=JSONResponse({'business':{'payment_mode':effective_payment,'name':b['name'],'slug':b['slug'],'color':b['color'],'logo':b['logo'],'hero_image':b.get('hero_image'),'qr_mode':b.get('qr_mode','pay_first')},'products':[read_product(x) for x in p]})
    # Fijar identificador de dispositivo al abrir menú ANTES de intentar comprar.
    # Si se pierde la respuesta del POST, el reintento conserva la misma cookie.
    raw=req.cookies.get('ml_device','')
    if not 20<=len(raw)<=120:raw=secrets.token_urlsafe(24)
    response.set_cookie('ml_device',raw,httponly=True,secure=req.url.scheme=='https',samesite='lax',max_age=30*86400)
    response.headers['Cache-Control']='no-store'
    return response

@app.post('/api/public/{slug}/orders',status_code=201)
async def public_order(req:Request,slug:str,data:OrderData):
    b=public_business(slug)
    raw=req.cookies.get('ml_device','')
    if len(raw)<20 or len(raw)>120:raw=secrets.token_urlsafe(24)
    host=req.client.host if req.client else 'unknown'
    out=await create_order(b['id'],data,True,digest(raw),digest(host))
    response=JSONResponse(out,status_code=201)
    response.set_cookie('ml_device',raw,httponly=True,secure=req.url.scheme=='https',samesite='lax',max_age=30*86400)
    return response

@app.get('/api/public/{slug}/track/{oid}')
def public_tracking(slug:str,oid:str,token:str=''):
    b=public_business(slug)
    if len(token)<30:fail(403,'Código de seguimiento inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE');expire_pending(con,b['id'])
        order=con.execute('SELECT id,folio,status,total_cents,tracking_hash,created_at,refunded_at,split_at,kitchen_stage,settled_cents,paid_at,qr_mode FROM orders WHERE id=? AND business_id=? AND public_order=1',(oid,b['id'])).fetchone()
    if not order or not order['tracking_hash'] or not hmac.compare_digest(order['tracking_hash'],digest(token)):fail(404,'Seguimiento no encontrado')
    result={'folio':order['folio'],'status':'refunded' if order['refunded_at'] else order['status'],'total_cents':order['total_cents'],'created_at':order['created_at'],'kitchen_stage':order['kitchen_stage'],'qr_mode':order['qr_mode'],'remaining_cents':0 if order['paid_at'] else order['total_cents']-order['settled_cents']}
    if order['split_at']:
        with connection() as con:
            children=con.execute('SELECT folio,status,total_cents,refunded_at FROM orders WHERE business_id=? AND parent_order_id=? ORDER BY folio',(b['id'],oid)).fetchall()
        result['status']='split'
        result['accounts']=[{'folio':r['folio'],'status':'refunded' if r['refunded_at'] else r['status'],'total_cents':r['total_cents']} for r in children]
        result['total_cents']=sum(r['total_cents'] for r in children)
    return result

@app.get('/api/public/{slug}/board')
def waiting_screen(slug:str):
    b=public_business(slug)
    with connection() as con:
        rows=con.execute("SELECT folio,CASE WHEN kitchen_stage='preparing' THEN 'paid' WHEN kitchen_stage='ready' THEN 'ready' ELSE status END AS status FROM orders WHERE business_id=? AND business_day=? AND (kitchen_stage IN ('preparing','ready') OR (kitchen_stage IS NULL AND status IN ('paid','ready'))) AND status!='cancelled' AND refunded_at IS NULL ORDER BY updated_at DESC LIMIT 30",(b['id'],datetime.now(BUSINESS_TIMEZONE).strftime('%Y-%m-%d'))).fetchall()
    return {'business':b['name'],'ready':[r['folio'] for r in rows if r['status']=='ready'],'preparing':[r['folio'] for r in rows if r['status']=='paid']}

@app.get('/api/public/{slug}/qr.png')
def qr(slug:str,req:Request,table:str|None=None):
    b=public_business(slug)
    if table:
        with connection() as con:resolve_table(con,b['id'],table)
    url=(PUBLIC_BASE_URL or str(req.base_url).rstrip('/'))+'/pedido/'+quote(slug)
    if table:url+='?table='+quote(table,safe='')
    im=qrcode.make(url)
    stream=io.BytesIO();im.save(stream,format='PNG')
    return Response(stream.getvalue(),media_type='image/png',headers={'Cache-Control':'no-store'})

@app.get('/api/businesses/{bid}/staff')
def staff(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:
        rows=con.execute(f"""SELECT u.id,u.email,u.display_name,{ROLE_SQL} AS role,m.active,CASE WHEN arch.user_id IS NULL THEN 0 ELSE 1 END archived,
          COALESCE(ks.enabled,0) kiosk_seat_enabled,
          COALESCE(ks.suspended_plan,0) kiosk_suspended_plan
          FROM memberships m JOIN users u ON u.id=m.user_id
          LEFT JOIN kiosk_staff_seats ks ON ks.business_id=m.business_id AND ks.user_id=m.user_id
          LEFT JOIN archived_staff arch ON arch.business_id=m.business_id AND arch.user_id=m.user_id
          WHERE m.business_id=? ORDER BY archived,u.display_name""",(bid,)).fetchall()
    with connection() as con:
        result=[]
        for row in rows:
            item=serialize(row)
            item['modules']=employee_sections(con,bid,row['id'],row['role'])
            result.append(item)
    return {'staff':result}

@app.put('/api/businesses/{bid}/staff/{user_id}/modules')
def update_staff_modules(req:Request,bid:str,user_id:str,data:StaffModulesUpdate):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute('SELECT role FROM memberships WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not row:fail(404,'Empleado no encontrado en este negocio')
        if row['role']=='owner':fail(403,'Los permisos del propietario no se pueden restringir')
        modules=save_employee_sections(con,bid,user_id,data.modules)
        audit(con,bid,actor['id'],'staff_modules_updated',{'user_id':user_id,'modules':modules})
    return {'ok':True,'modules':modules}

@app.post('/api/businesses/{bid}/staff')
def add_staff(req:Request,bid:str,data:StaffData):
    actor,_=require_business(req,bid,('owner',))
    email=data.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):fail(400,'Correo inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():fail(409,'Correo ya registrado: usa otro correo en esta versión')
        uid=tid()
        commercial=read_commercial_plan(bid)
        add_to_flowpass=(data.assign_flowpass or (commercial['plan'] is not None and commercial['flowpass_tier'] is not None and not commercial['orders']))
        add_to_kiosk=bool(commercial['plan'] in ('kiostap_esencial','kiostap_pro','combo_pro_negocio'))
        if add_to_kiosk:verify_kiosk_staff_add(con,bid)
        if data.role=='waiter' and add_to_flowpass:fail(422,'El perfil de mesero es exclusivo de KiosTap')
        if add_to_flowpass:verify_flowpass_staff_add(con,bid,data.role)
        con.execute('INSERT INTO users(id,email,display_name,password_hash,active) VALUES(?,?,?,?,1)',(uid,email,data.name.strip(),new_hash(data.password)))
        con.execute('INSERT INTO memberships VALUES(?,?,?,1)',(bid,uid,'kitchen' if data.role=='waiter' else data.role))
        if data.role=='waiter':con.execute("INSERT INTO restaurant_staff_roles VALUES(?,?,'waiter')",(bid,uid))
        modules=save_employee_sections(con,bid,uid,data.modules if data.modules is not None else list(EMPLOYEE_DEFAULTS[data.role]))
        if add_to_flowpass:assign_flowpass_staff(con,bid,uid)
        if add_to_kiosk:assign_kiosk_staff(con,bid,uid)
        audit(con,bid,actor['id'],'staff_created',{'user_id':uid,'role':data.role,'flowpass':add_to_flowpass,'kiosk':add_to_kiosk,'modules':modules})
    return {'id':uid}

@app.post('/api/businesses/{bid}/staff/{user_id}/deactivate')
def deactivate_staff(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    if actor['id']==user_id:fail(400,'No puedes desactivar tu propia cuenta')
    with connection() as con:
        result=con.execute("UPDATE memberships SET active=0 WHERE business_id=? AND user_id=? AND role!='owner'",(bid,user_id))
        if not result.rowcount:fail(404,'Empleado no encontrado')
        con.execute('UPDATE flowpass_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        audit(con,bid,actor['id'],'staff_deactivated',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/archive')
def archive_staff(req:Request,bid:str,user_id:str):
    """Remove a former employee from the normal roster without deleting sales/audit history."""
    actor,_=require_business(req,bid,('owner',))
    if actor['id']==user_id:fail(403,'No puedes retirar tu propia cuenta')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        member=con.execute("SELECT role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not member:fail(404,'Cuenta no encontrada en este negocio')
        if member['role']=='owner':fail(403,'No se puede retirar al dueño del negocio')
        if con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(409,'Esta cuenta ya está retirada')
        con.execute('UPDATE memberships SET active=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('INSERT INTO archived_staff VALUES(?,?,?)',(bid,user_id,now()))
        con.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('UPDATE flowpass_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        # Invalidate the employee's old browser sessions. If they work for another
        # business they can sign in again and keep access to that other business.
        con.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
        audit(con,bid,actor['id'],'staff_archived',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/restore')
def restore_staff(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        member=con.execute("SELECT role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not member:fail(404,'Cuenta no encontrada')
        if member['role']=='owner':fail(403,'No se puede modificar al dueño')
        if not con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(409,'La cuenta no está retirada')
        # Restore as inactive, never silently grant a seat or live access.
        con.execute('DELETE FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id))
        con.execute('UPDATE memberships SET active=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        audit(con,bid,actor['id'],'staff_restored_inactive',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/kiosk-seats/{user_id}/enable')
def enable_kiosk_seat(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT role,active FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not m or m['role']=='owner' or not m['active'] or con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():
            fail(400,'Activa primero la cuenta del empleado')
        assigned=con.execute('SELECT enabled FROM kiosk_staff_seats WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not assigned or not assigned['enabled']:
            verify_kiosk_staff_add(con,bid)
            assign_kiosk_staff(con,bid,user_id)
        audit(con,bid,actor['id'],'kiosk_seat_enabled',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/kiosk-seats/{user_id}/disable')
def disable_kiosk_seat(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not m or m['role']=='owner':fail(404,'Empleado no encontrado')
        con.execute('UPDATE kiosk_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        audit(con,bid,actor['id'],'kiosk_seat_disabled',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/reset-password')
def reset_staff_password(req:Request,bid:str,user_id:str,data:ResetStaffPassword):
    actor,_=require_business(req,bid,('owner',))
    if actor['id']==user_id:fail(400,'Usa cambiar mi contraseña para tu cuenta')
    with connection() as con:
        member=con.execute('SELECT role FROM memberships WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not member or member['role']=='owner':fail(403,'Solo puedes restablecer claves de empleados')
        con.execute('UPDATE users SET password_hash=? WHERE id=?',(new_hash(data.new_password),user_id))
        con.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
        audit(con,bid,actor['id'],'staff_password_reset',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/staff/{user_id}/reactivate')
def reactivate_staff(req:Request,bid:str,user_id:str):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT role,active FROM memberships WHERE business_id=? AND user_id=? AND role!='owner'",(bid,user_id)).fetchone()
        if not m:fail(404,'Empleado no encontrado')
        if con.execute('SELECT 1 FROM archived_staff WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(409,'Cuenta retirada. Restáurala antes de activarla')
        license=con.execute('SELECT plan FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone()
        if license:
            from commercial_plans import PLANS
            if PLANS[license['plan']]['orders']:verify_kiosk_staff_add(con,bid)
        result=con.execute("UPDATE memberships SET active=1 WHERE business_id=? AND user_id=? AND role!='owner'",(bid,user_id))
        if not result.rowcount:fail(404,'Empleado no encontrado')
        if license and PLANS[license['plan']]['orders']:assign_kiosk_staff(con,bid,user_id)
        audit(con,bid,actor['id'],'staff_reactivated',{'user_id':user_id})
    return {'ok':True}


@app.post('/api/businesses/{bid}/flowpass-seats/{user_id}/enable')
def enable_flowpass_seat(bid:str,user_id:str,req:Request):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        m=con.execute("SELECT active,role FROM memberships WHERE business_id=? AND user_id=?",(bid,user_id)).fetchone()
        if not m or m['role']=='owner' or not m['active']:fail(400,'Empleado no disponible')
        if con.execute('SELECT 1 FROM restaurant_staff_roles WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone():fail(422,'El perfil de mesero es exclusivo de KiosTap')
        assigned=con.execute('SELECT enabled FROM flowpass_staff_seats WHERE business_id=? AND user_id=?',(bid,user_id)).fetchone()
        if not assigned or not assigned['enabled']:
            verify_flowpass_staff_add(con,bid,m['role'])
            assign_flowpass_staff(con,bid,user_id)
        audit(con,bid,actor['id'],'flowpass_seat_enabled',{'user_id':user_id})
    return {'ok':True}

@app.post('/api/businesses/{bid}/flowpass-seats/{user_id}/disable')
def disable_flowpass_seat(bid:str,user_id:str,req:Request):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        changed=con.execute('UPDATE flowpass_staff_seats SET enabled=0,suspended_plan=0 WHERE business_id=? AND user_id=?',(bid,user_id))
        if not changed.rowcount:fail(404,'Lugar FlowPass no encontrado')
        audit(con,bid,actor['id'],'flowpass_seat_disabled',{'user_id':user_id})
    return {'ok':True}

@app.put('/api/businesses/{bid}/branding')
def branding(req:Request,bid:str,data:BrandData):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        con.execute('UPDATE businesses SET name=?,color=? WHERE id=?',(data.name.strip(),data.color,bid))
        audit(con,bid,actor['id'],'branding_updated')
    return {'ok':True}


@app.post('/api/businesses/{bid}/logo')
async def upload_logo(req:Request,bid:str,file:UploadFile=File(...)):
    actor,_=require_business(req,bid,('owner',))
    raw=await file.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:fail(413,'Logo demasiado pesado')
    try:
        picture=Image.open(io.BytesIO(raw));picture.verify()
        picture=Image.open(io.BytesIO(raw))
        if picture.format not in ('PNG','JPEG','WEBP'):fail(400,'Formato no permitido')
        picture.thumbnail((512,512));picture=picture.convert('RGBA')
        folder=MEDIA/bid;folder.mkdir(parents=True,exist_ok=True)
        filename='logo-'+tid()+'.webp';picture.save(folder/filename,'WEBP',quality=85)
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError):fail(400,'Imagen inválida')
    uri='/uploads/'+bid+'/'+filename
    with connection() as con:
        con.execute('UPDATE businesses SET logo=? WHERE id=?',(uri,bid))
        audit(con,bid,actor['id'],'logo_updated')
    return {'url':uri}

def _remove_previous_hero(bid: str, uri: str | None):
    """Only clean the replaced asset under this tenant's uploads directory."""
    if not uri or not uri.startswith('/uploads/' + bid + '/hero-'):
        return
    filename = uri.rsplit('/', 1)[-1]
    if not re.fullmatch(r'hero-[0-9a-f-]{36}\.webp', filename):
        return
    try:
        (MEDIA / bid / filename).unlink(missing_ok=True)
    except OSError:
        pass


@app.post('/api/businesses/{bid}/hero')
async def upload_business_hero(req: Request, bid: str, file: UploadFile = File(...)):
    """Owner-only, size-limited and re-encoded business cover stored on persistent disk."""
    actor, _ = require_business(req, bid, ('owner',))
    raw = await file.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        fail(413, 'La portada supera 4 MB')
    try:
        source = Image.open(io.BytesIO(raw))
        source.verify()
        source = Image.open(io.BytesIO(raw))
        if source.format not in ('PNG', 'JPEG', 'WEBP') or getattr(source, 'is_animated', False):
            fail(400, 'Usa una imagen PNG, JPG o WebP estática')
        # iPhone JPEG EXIF orientation must be applied before stripping metadata.
        source = ImageOps.exif_transpose(source)
        source.thumbnail((1800, 1000))
        # Re-encode without client metadata or EXIF.
        image = source.convert('RGB')
        folder = MEDIA / bid
        folder.mkdir(parents=True, exist_ok=True)
        filename = 'hero-' + tid() + '.webp'
        output = folder / filename
        image.save(output, 'WEBP', quality=83, method=5)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        fail(400, 'La imagen no es válida')
    uri = '/uploads/' + bid + '/' + filename
    try:
        with connection() as con:
            old = con.execute('SELECT hero_image FROM businesses WHERE id=?', (bid,)).fetchone()
            if not old:
                fail(404, 'Negocio no encontrado')
            con.execute('UPDATE businesses SET hero_image=? WHERE id=?', (uri, bid))
            audit(con, bid, actor['id'], 'hero_updated')
    except Exception:
        output.unlink(missing_ok=True)
        raise
    _remove_previous_hero(bid, old['hero_image'])
    return {'url': uri}


@app.delete('/api/businesses/{bid}/hero')
def delete_business_hero(req: Request, bid: str):
    actor, _ = require_business(req, bid, ('owner',))
    with connection() as con:
        old = con.execute('SELECT hero_image FROM businesses WHERE id=?', (bid,)).fetchone()
        if not old:
            fail(404, 'Negocio no encontrado')
        con.execute('UPDATE businesses SET hero_image=NULL WHERE id=?', (bid,))
        audit(con, bid, actor['id'], 'hero_removed')
    _remove_previous_hero(bid, old['hero_image'])
    return {'ok': True}


@app.get('/api/businesses/{bid}/audit')
def audit_log(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:
        rows=con.execute('''SELECT a.id,a.action,a.details,a.created_at,u.display_name AS actor FROM audit a LEFT JOIN users u ON u.id=a.actor_id WHERE a.business_id=? ORDER BY a.id DESC LIMIT 150''',(bid,)).fetchall()
    return {'events':[serialize(r) for r in rows]}

def report_data(con,bid):
    # Venta bruta en día del cobro; devolución en día de devolución.
    # Mantiene ambas operaciones auditables, incluidos cierres de caja distintos.
    # Process the entire order history incrementally: no silent 30k-row truncation.
    # EXISTS uses the business/order payment index and avoids materializing a huge
    # set of payment IDs merely to distinguish legacy from service-managed sales.
    rows=con.execute("""SELECT o.id,o.items,o.total_cents,o.paid_at,o.refunded_at,
      EXISTS(SELECT 1 FROM restaurant_payments p
             WHERE p.business_id=o.business_id AND p.order_id=o.id) AS has_tender
      FROM orders o WHERE o.business_id=?
        AND o.status IN ('paid','ready','delivered') AND o.paid_at IS NOT NULL
      ORDER BY o.paid_at DESC""",(bid,))
    day=defaultdict(int);hour=defaultdict(int);product=defaultdict(lambda:[0,0])
    gross=0;refunded=0;count=0;refunded_count=0;gross_order_count=0
    for row in rows:
        gross_order_count+=1
        sold_at=datetime.fromisoformat(row['paid_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['total_cents']
        recorded=bool(row['has_tender'])
        if not recorded:
            gross+=value
            day[sold_at.strftime('%Y-%m-%d')]+=value
            hour[sold_at.strftime('%Y-%m-%dT%H')]+=value
        is_refunded=bool(row['refunded_at'])
        if is_refunded:
            refunded_count+=1
            # Legacy full refunds and new payment-level refunds are distinct ledgers.
            # The latter are booked below, so do not subtract both for one order.
            if not recorded:
                refunded+=value
                refund_at=datetime.fromisoformat(row['refunded_at']).astimezone(BUSINESS_TIMEZONE)
                day[refund_at.strftime('%Y-%m-%d')]-=value
                hour[refund_at.strftime('%Y-%m-%dT%H')]-=value
        else:
            count+=1
            for item in json.loads(row['items']):
                p=product[item['name']];p[0]+=item['quantity'];p[1]+=item['subtotal_cents']
    # Recorded partial tenders count on their own collection date, once only.
    for row in con.execute('SELECT amount_cents,created_at FROM restaurant_payments WHERE business_id=?',(bid,)):
        at=datetime.fromisoformat(row['created_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['amount_cents'];gross+=value
        day[at.strftime('%Y-%m-%d')]+=value;hour[at.strftime('%Y-%m-%dT%H')]+=value
    for row in con.execute('SELECT amount_cents,created_at FROM restaurant_refunds WHERE business_id=?',(bid,)):
        at=datetime.fromisoformat(row['created_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['amount_cents'];refunded+=value
        day[at.strftime('%Y-%m-%d')]-=value;hour[at.strftime('%Y-%m-%dT%H')]-=value
    # Quick sales are independent payments and must be counted exactly once;
    # manual expenses are intentionally excluded from revenue.
    manual_sales=con.execute("SELECT amount_cents,created_at FROM kt_manual_entries WHERE business_id=? AND kind='sale'",(bid,))
    manual_sales_count=0
    for row in manual_sales:
        manual_sales_count+=1
        at=datetime.fromisoformat(row['created_at']).astimezone(BUSINESS_TIMEZONE)
        value=row['amount_cents'];gross+=value
        day[at.strftime('%Y-%m-%d')]+=value;hour[at.strftime('%Y-%m-%dT%H')]+=value
    net=gross-refunded
    return {'total_cents':net,'net_cents':net,'gross_cents':gross,'refunded_cents':refunded,
            'count':count,'gross_count':gross_order_count,'refunded_count':refunded_count,'manual_sales_count':manual_sales_count,
            'by_day':dict(sorted(day.items())), 'by_hour':dict(sorted(hour.items())),
            'by_product':[{'name':k,'quantity':v[0],'sales_cents':v[1]} for k,v in sorted(product.items(),key=lambda x:-x[1][1])]}

@app.get('/api/businesses/{bid}/reports')
def reports(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:r=report_data(con,bid)
    return r

@app.get('/api/businesses/{bid}/reports.xlsx')
def excel_report(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:r=report_data(con,bid)
    w=Workbook();s=w.active;s.title='Resumen'
    for label,value in [('Ventas brutas MXN',r['gross_cents']/100),('Devoluciones MXN',r['refunded_cents']/100),
                        ('Ventas netas MXN',r['net_cents']/100),('Órdenes vigentes',r['count']),
                        ('Órdenes devueltas',r['refunded_count'])]:s.append([label,value])
    for title,header,rows in [
        ('Por día',['Fecha','Ventas MXN'],[[k,v/100] for k,v in r['by_day'].items()]),
        ('Por hora',['Hora','Ventas MXN'],[[k,v/100] for k,v in r['by_hour'].items()]),
        ('Por producto',['Producto','Cantidad','Ventas MXN'],[[p['name'],p['quantity'],p['sales_cents']/100] for p in r['by_product']])]:
        t=w.create_sheet(title);t.append(header)
        for row in rows:t.append(row)
        for cell in t[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='177B62')
        t.column_dimensions['A'].width=38;t.column_dimensions['B'].width=20;t.column_dimensions['C'].width=18
    out=io.BytesIO();w.save(out);out.seek(0)
    return StreamingResponse(out,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="mesa_lista_reporte.xlsx"'})

class OpenShift(BaseModel): opening_cents:int=Field(ge=0,le=100000000)
class CloseShift(BaseModel): counted_cents:int=Field(ge=0,le=100000000)
class CashMove(BaseModel):
    kind:str=Field(pattern='^(in|out)$')
    amount_cents:StrictInt=Field(gt=0,le=100000000)
    note:str=Field(min_length=3,max_length=180)
    # Check missing fields after authorization to preserve permission semantics.
    client_key:str|None=Field(default=None,min_length=12,max_length=80)
    shift_id:str|None=Field(default=None,min_length=1,max_length=80)
@app.get('/api/businesses/{bid}/shift')
def shift(req:Request,bid:str):
    require_business(req,bid,('owner','cashier'))
    with connection() as con:
        s=con.execute('SELECT * FROM shifts WHERE business_id=? ORDER BY opened_at DESC LIMIT 1',(bid,)).fetchone()
        if not s:return {'shift':None}
        ev=con.execute('SELECT * FROM cash_events WHERE shift_id=? ORDER BY created_at DESC',(s['id'],)).fetchall()
    data=serialize(s);data['events']=[serialize(v) for v in ev]
    data['expected_cents']=s['opening_cents']+sum(v['amount_cents']*(1 if v['kind'] in ('in','sale') else -1) for v in ev)
    return {'shift':data}
@app.post('/api/businesses/{bid}/shift/open')
def open_shift(req:Request,bid:str,data:OpenShift):
    u,_=require_business(req,bid,('owner','cashier'))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT 1 FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone():fail(409,'Ya hay un turno abierto')
        con.execute('INSERT INTO shifts(id,business_id,opened_by,opening_cents,opened_at) VALUES(?,?,?,?,?)',(tid(),bid,u['id'],data.opening_cents,now()))
        audit(con,bid,u['id'],'shift_open',{'opening_cents':data.opening_cents})
    return {'ok':True}
@app.post('/api/businesses/{bid}/shift/movement')
def cash_movement(req:Request,bid:str,data:CashMove):
    u,_=require_business(req,bid,('owner',))
    if not data.client_key or not data.shift_id:
        fail(428,'Actualiza la aplicación antes de registrar movimientos de caja')
    note=data.note.strip()
    if len(note)<3:fail(422,'Indica un motivo de al menos 3 caracteres')
    payload=json.dumps([u['id'],data.shift_id,data.kind,data.amount_cents,note],ensure_ascii=False,separators=(',',':'))
    fingerprint=hmac.new(TRACK_KEY,payload.encode(),hashlib.sha256).hexdigest()
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        previous=con.execute('SELECT request_hash,event_id FROM cash_movement_requests WHERE business_id=? AND client_key=?',(bid,data.client_key)).fetchone()
        if previous:
            if not hmac.compare_digest(previous['request_hash'],fingerprint):
                fail(409,'Esta clave ya corresponde a otro movimiento de caja')
            return {'ok':True,'event_id':previous['event_id']}
        s=con.execute('SELECT * FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()
        if not s:fail(409,'No hay turno abierto')
        if s['id']!=data.shift_id:fail(409,'El turno cambió. Revisa la caja antes de registrar el movimiento')
        balance=s['opening_cents']+con.execute("SELECT coalesce(sum(CASE WHEN kind IN ('in','sale') THEN amount_cents ELSE -amount_cents END),0) FROM cash_events WHERE shift_id=?",(s['id'],)).fetchone()[0]
        if data.kind=='out' and data.amount_cents>balance:
            fail(409,'El retiro supera el efectivo disponible en el turno')
        event_id=tid()
        con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',(event_id,s['id'],bid,u['id'],data.kind,data.amount_cents,note,now(),None))
        con.execute('INSERT INTO cash_movement_requests VALUES(?,?,?,?)',(bid,data.client_key,fingerprint,event_id))
        audit(con,bid,u['id'],'cash_movement',{'type':data.kind,'amount_cents':data.amount_cents,'note':note})
    return {'ok':True,'event_id':event_id}
@app.post('/api/businesses/{bid}/shift/close')
def close_shift(req:Request,bid:str,data:CloseShift):
    u,_=require_business(req,bid,('owner','cashier'))
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        s=con.execute('SELECT * FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()
        if not s:fail(409,'No hay turno abierto')
        events=con.execute('SELECT kind,amount_cents FROM cash_events WHERE shift_id=?',(s['id'],)).fetchall()
        expected=s['opening_cents']+sum(e['amount_cents']*(1 if e['kind'] in ('in','sale') else -1) for e in events)
        con.execute('UPDATE shifts SET closed_at=?,closing_cents=? WHERE id=?',(now(),data.counted_cents,s['id']))
        audit(con,bid,u['id'],'shift_closed',{'counted':data.counted_cents,'expected':expected,'difference':data.counted_cents-expected})
    return {'expected_cents':expected,'difference_cents':data.counted_cents-expected}

def platform_auth(req:Request):
    # Validar cookie HttpOnly de sesión. En producción NO se admite Bearer.
    # Antes de este ajuste el panel de plataforma requería un Bearer aunque
    # los navegadores nuevos lo eliminan; eso bloqueaba la consola comercial.
    u=require_login(req)
    if u.get('is_platform_admin'):return u
    fail(403,'Solo el administrador general puede realizar esta acción')

@app.get('/api/platform/businesses')
def platform_list(req:Request):
    platform_auth(req)
    with connection() as con:
        rows=con.execute('''SELECT b.id,b.slug,b.name,b.active,b.subscription,b.created_at,
               fe.status AS flowpass_status,fe.paid_until AS flowpass_paid_until
               FROM businesses b LEFT JOIN feature_entitlements fe
               ON fe.business_id=b.id AND fe.feature='flowpass'
               ORDER BY b.created_at DESC LIMIT 1000''').fetchall()
    from feature_access import licensed
    return {'businesses':[{**serialize(x), 'flowpass_active': licensed(x['flowpass_status'], x['flowpass_paid_until'], bool(x['active']))} for x in rows]}
@app.put('/api/platform/businesses/{bid}')
def platform_update(req:Request,bid:str,data:PlatformUpdate):
    platform_auth(req)
    with connection() as con:
        r=con.execute('UPDATE businesses SET active=?,subscription=? WHERE id=?',(int(data.active),data.subscription,bid))
        if not r.rowcount:fail(404,'Negocio no encontrado')
        audit(con,bid,None,'subscription_updated',{'active':data.active,'subscription':data.subscription})
    return {'ok':True}

@app.post('/api/platform/businesses',status_code=201)
def platform_create_business(req:Request,data:Register):
    administrator=platform_auth(req)
    if administrator.get('id') is None:fail(403,'Usa una sesión personal para crear negocios')
    email=data.email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):fail(400,'Correo inválido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT 1 FROM users WHERE email=?',(email,)).fetchone():fail(409,'El correo del dueño ya está registrado')
        if con.execute('SELECT 1 FROM businesses WHERE slug=?',(data.slug,)).fetchone():fail(409,'Identificador en uso')
        owner_id,bid=tid(),tid()
        con.execute('INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)',(owner_id,email,data.name.strip(),new_hash(data.password)))
        con.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',(bid,data.slug,data.business_name.strip(),now()))
        con.execute("INSERT INTO memberships VALUES(?,?,'owner',1)",(bid,owner_id))
        audit(con,bid,administrator['id'],'platform_business_created',{'owner_id':owner_id})
    return {'business_id':bid,'owner_id':owner_id,'slug':data.slug}

@app.websocket('/api/live/{bid}')
async def live(ws:WebSocket,bid:str):
    origin=ws.headers.get('origin','')
    if origin:
        url=urlsplit(origin)
        allowed_scheme='https' if ws.url.scheme=='wss' else 'http'
        if url.scheme != allowed_scheme or url.netloc.lower()!=ws.url.netloc.lower():
            await ws.close(code=1008);return
    elif operating_mode() == 'production':
        await ws.close(code=1008);return
    await ws.accept()
    registered=False
    try:
        data=await asyncio.wait_for(ws.receive_json(),timeout=8)
        token=ws.cookies.get('kt_session','')
        if not token and operating_mode()!='production' and os.getenv('MESA_LEGACY_BEARER_AUTH','1')=='1':
            token=str(data.get('token','')) if isinstance(data,dict) else ''
        if not websocket_authorized(token,bid):
            await ws.close(code=1008);return
        app.state.ws_tokens[ws]=token
        app.state.ws_connections[bid].add(ws)
        registered=True
        await ws.send_json({'type':'connected','business_id':bid,
                            'payload':{'online':len(app.state.ws_connections[bid])}})
        await send_live(bid,'presence_changed',{'online':len(app.state.ws_connections[bid])})
        while True:
            # El navegador manda un latido para detectar redes inestables.
            # La validación recurrente impide que una sesión revocada permanezca viva.
            try:
                message=await asyncio.wait_for(ws.receive_text(),timeout=18)
            except asyncio.TimeoutError:
                message=''
            if not websocket_authorized(token,bid):
                await ws.close(code=1008)
                return
            if message=='ping':
                await ws.send_json({'type':'pong','business_id':bid})
    except (WebSocketDisconnect,asyncio.TimeoutError,RuntimeError):
        pass
    finally:
        app.state.ws_connections[bid].discard(ws)
        app.state.ws_tokens.pop(ws,None)
        if registered:
            await send_live(bid,'presence_changed',{'online':len(app.state.ws_connections[bid])})


# --- Inventory / recipe / historical cost: KiosTap commercial (owner only) ---
class InventoryIngredient(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    unit:str=Field(min_length=1,max_length=20)
    stock_milli:int=Field(ge=0,le=1000000000)
    alert_milli:int=Field(default=0,ge=0,le=1000000000)
    cost_per_unit_cents:int|None=Field(default=None,ge=0,le=10000000)
class InventoryUpdate(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    unit:str=Field(min_length=1,max_length=20)
    alert_milli:int=Field(ge=0,le=1000000000)
    cost_per_unit_cents:int|None=Field(default=None,ge=0,le=10000000)
class InventoryAdjust(BaseModel):
    delta_milli:int=Field(ge=-1000000000,le=1000000000)
    reason:str=Field(min_length=3,max_length=180)
class RecipePart(BaseModel):
    ingredient_id:str=Field(min_length=1,max_length=100)
    quantity_milli:int=Field(gt=0,le=1000000000)
class RecipeData(BaseModel):
    ingredients:list[RecipePart]=Field(max_length=30)

@app.get('/api/businesses/{bid}/inventory')
def inventory_list(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:
        ingredients=con.execute('SELECT * FROM inventory_ingredients WHERE business_id=? ORDER BY name',(bid,)).fetchall()
        extra_recipes=con.execute('SELECT * FROM inventory_extra_recipes WHERE business_id=?',(bid,)).fetchall()
        recipes=con.execute('SELECT * FROM inventory_recipes WHERE business_id=? ORDER BY product_id',(bid,)).fetchall()
        movements=con.execute('SELECT * FROM inventory_movements WHERE business_id=? ORDER BY id DESC LIMIT 100',(bid,)).fetchall()
    return {'ingredients':[serialize(x) for x in ingredients], 'recipes':[serialize(x) for x in recipes],'extra_recipes':[serialize(x) for x in extra_recipes],
            'movements':[serialize(x) for x in movements]}

@app.post('/api/businesses/{bid}/inventory/ingredients',status_code=201)
def inventory_create(req:Request,bid:str,data:InventoryIngredient):
    actor,_=require_business(req,bid,('owner',))
    iid=tid()
    with connection() as con:
        con.execute('''INSERT INTO inventory_ingredients
          (business_id,id,name,unit,stock_milli,alert_milli,cost_per_unit_cents) VALUES (?,?,?,?,?,?,?)''',
          (bid,iid,data.name.strip(),data.unit.strip(),data.stock_milli,data.alert_milli,data.cost_per_unit_cents))
        audit(con,bid,actor['id'],'inventory_created',{'ingredient_id':iid})
        if data.stock_milli:
            con.execute('''INSERT INTO inventory_movements
              (business_id,ingredient_id,delta_milli,reason,actor_id,recorded_at)
              VALUES (?,?,?,?,?,?)''',(bid,iid,data.stock_milli,'Existencia inicial',actor['id'],now()))
    return {'id':iid}

@app.put('/api/businesses/{bid}/inventory/ingredients/{iid}')
def inventory_update(req:Request,bid:str,iid:str,data:InventoryUpdate):
    actor,_=require_business(req,bid,('owner',))
    with connection() as con:
        current=con.execute('SELECT unit FROM inventory_ingredients WHERE business_id=? AND id=?',(bid,iid)).fetchone()
        if not current:fail(404,'Ingrediente inexistente en este negocio')
        # Changing units would reinterpret stored stock, historical ledger and recipes.
        if current['unit']!=data.unit.strip():fail(409,'La unidad de medida no se puede cambiar; crea un ingrediente nuevo')
        row=con.execute('''UPDATE inventory_ingredients SET name=?,unit=?,alert_milli=?,cost_per_unit_cents=?
          WHERE business_id=? AND id=?''',(data.name.strip(),data.unit.strip(),data.alert_milli,
          data.cost_per_unit_cents,bid,iid))
        if row.rowcount!=1:fail(404,'Ingrediente inexistente en este negocio')
        audit(con,bid,actor['id'],'inventory_updated',{'ingredient_id':iid})
    return {'ok':True}

@app.post('/api/businesses/{bid}/inventory/ingredients/{iid}/adjust')
def inventory_adjust(req:Request,bid:str,iid:str,data:InventoryAdjust):
    actor,_=require_business(req,bid,('owner',))
    if data.delta_milli==0:fail(400,'El ajuste no puede ser cero')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        changed=con.execute('''UPDATE inventory_ingredients SET stock_milli=stock_milli+?
          WHERE business_id=? AND id=? AND stock_milli+?>=0''',(data.delta_milli,bid,iid,data.delta_milli))
        if changed.rowcount!=1:fail(409,'Ingrediente ajeno, inexistente o existencias insuficientes')
        con.execute('''INSERT INTO inventory_movements
          (business_id,ingredient_id,delta_milli,reason,actor_id,recorded_at)
          VALUES (?,?,?,?,?,?)''',(bid,iid,data.delta_milli,data.reason.strip(),actor['id'],now()))
        audit(con,bid,actor['id'],'inventory_adjusted',{'ingredient_id':iid,'delta_milli':data.delta_milli,'reason':data.reason.strip()})
    return {'ok':True}

@app.put('/api/businesses/{bid}/inventory/products/{pid}/recipe')
def inventory_recipe(req:Request,bid:str,pid:str,data:RecipeData):
    actor,_=require_business(req,bid,('owner',))
    ids=[part.ingredient_id for part in data.ingredients]
    if len(ids)!=len(set(ids)):fail(400,'Ingrediente repetido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        if not con.execute('SELECT 1 FROM products WHERE business_id=? AND id=?',(bid,pid)).fetchone():
            fail(404,'Producto inexistente en este negocio')
        for part in data.ingredients:
            if not con.execute('SELECT 1 FROM inventory_ingredients WHERE business_id=? AND id=?',(bid,part.ingredient_id)).fetchone():
                fail(400,'Ingrediente inexistente o ajeno al negocio')
        con.execute('DELETE FROM inventory_recipes WHERE business_id=? AND product_id=?',(bid,pid))
        for part in data.ingredients:
            con.execute('''INSERT INTO inventory_recipes(business_id,product_id,ingredient_id,quantity_milli)
              VALUES(?,?,?,?)''',(bid,pid,part.ingredient_id,part.quantity_milli))
        audit(con,bid,actor['id'],'recipe_updated',{'product_id':pid,'ingredient_count':len(ids)})
    return {'ok':True}

@app.put('/api/businesses/{bid}/inventory/products/{pid}/extras/{eid}/recipe')
def inventory_extra_recipe(req:Request,bid:str,pid:str,eid:str,data:RecipeData):
    actor,_=require_business(req,bid,('owner',))
    ids=[part.ingredient_id for part in data.ingredients]
    if len(ids)!=len(set(ids)):fail(400,'Ingrediente repetido')
    with connection() as con:
        con.execute('BEGIN IMMEDIATE')
        product=con.execute('SELECT extras FROM products WHERE business_id=? AND id=?',(bid,pid)).fetchone()
        if not product or not any(e['id']==eid for e in json.loads(product['extras'])):fail(404,'Extra inexistente en este producto')
        for part in data.ingredients:
            if not con.execute('SELECT 1 FROM inventory_ingredients WHERE business_id=? AND id=?',(bid,part.ingredient_id)).fetchone():fail(400,'Ingrediente inexistente o ajeno al negocio')
        con.execute('DELETE FROM inventory_extra_recipes WHERE business_id=? AND product_id=? AND extra_id=?',(bid,pid,eid))
        for part in data.ingredients:
            con.execute('INSERT INTO inventory_extra_recipes VALUES(?,?,?,?,?)',(bid,pid,eid,part.ingredient_id,part.quantity_milli))
        audit(con,bid,actor['id'],'extra_recipe_updated',{'product_id':pid,'extra_id':eid,'ingredient_count':len(ids)})
    return {'ok':True}

@app.get('/api/businesses/{bid}/profitability')
def inventory_report(req:Request,bid:str):
    require_business(req,bid,('owner',))
    with connection() as con:return inventory_profitability(con,bid)

@app.get('/api/health')
def health():
    try:
        with connection() as con:
            con.execute('SELECT 1').fetchone()
        return {'status':'ok','mode': operating_mode()}
    except sqlite3.Error:
        return JSONResponse({'status':'unavailable'}, status_code=503)

@app.get('/')
def root():return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/cloud')
def cloud():return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/simple')
def simple_workspace():
    # KiosTap Simple is the production default, also served from / and /cloud.
    return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/classic')
def classic_workspace():
    # Emergency compatibility view only. Not linked from the daily workflow.
    # Uses the same API, data and permissions; never creates another tenant.
    return FileResponse(WEB/'premium_online.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/kiostap_simple_v32.css')
def kiostap_simple_v32_css():
    return FileResponse(WEB/'kiostap_simple_v32.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/kiostap_prismatic_phase1.css')
def kiostap_prismatic_phase1_css():
    return FileResponse(WEB/'kiostap_prismatic_phase1.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/prismatic_motion_v1.css')
def prismatic_motion_css():
    return FileResponse(WEB/'prismatic_motion_v1.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/prismatic_motion_v1.js')
def prismatic_motion_js():
    return FileResponse(WEB/'prismatic_motion_v1.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_feedback_v4.css')
def visual_feedback_v4_css():
    return FileResponse(WEB/'visual_feedback_v4.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_feedback_v4.js')
def visual_feedback_v4_js():
    return FileResponse(WEB/'visual_feedback_v4.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v3.css')
def visual_v3_css():
    return FileResponse(WEB/'visual_experience_v3.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v3.js')
def visual_v3_js():
    return FileResponse(WEB/'visual_experience_v3.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v1.css')
def visual_experience_css():
    return FileResponse(WEB/'visual_experience_v1.css', media_type='text/css', headers={'Cache-Control':'public, max-age=300'})

@app.get('/visual_experience_v1.js')
def visual_experience_js():
    return FileResponse(WEB/'visual_experience_v1.js', media_type='application/javascript', headers={'Cache-Control':'public, max-age=300'})

@app.get('/customer_qr_v20.css')
def customer_qr_v20_css():
    return FileResponse(WEB/'customer_qr_v20.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

# Administrative CSS is served through explicit routes. The web directory is not
# mounted as a public static folder; missing routes left iPhone views unstyled.
@app.get('/admin_contrast_v46.css')
def admin_contrast_v46_css():
    return FileResponse(WEB/'admin_contrast_v46.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/admin_center_v47.css')
def admin_center_v47_css():
    return FileResponse(WEB/'admin_center_v47.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/control_drawer_v20.css')
def control_drawer_v20_css():
    return FileResponse(WEB/'control_drawer_v20.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/kiostap_integrated_shell_v18.css')
def kiostap_integrated_shell_css():
    return FileResponse(WEB/'kiostap_integrated_shell_v18.css', media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/brand_contrast_v21.js')
def brand_contrast_v21_js():
    return FileResponse(WEB/'brand_contrast_v21.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/brand_contrast_v21.css')
def brand_contrast_v21_css():
    return FileResponse(WEB/'brand_contrast_v21.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/menu_ocr_free_v28.js')
def menu_ocr_free_v28_js():
    return FileResponse(WEB/'menu_ocr_free_v28.js',media_type='application/javascript',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/menu_import_v26.css')
def menu_import_v26_css():
    return FileResponse(WEB/'menu_import_v26.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/kiostap_login_v38.css')
def kiostap_login_v38_css():
    return FileResponse(WEB/'kiostap_login_v38.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/mobile_cart_v25.css')
def mobile_cart_v25_css():
    return FileResponse(WEB/'mobile_cart_v25.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/iphone_layout_v23.css')
def iphone_layout_v23_css():
    return FileResponse(WEB/'iphone_layout_v23.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_simple_v34.css')
def flowpass_simple_v34_css():
    return FileResponse(WEB/'flowpass_simple_v34.css',media_type='text/css',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_simple_v34.js')
def flowpass_simple_v34_js():
    return FileResponse(WEB/'flowpass_simple_v34.js',media_type='application/javascript',
                        headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_unified_shell_v22.css')
def flowpass_unified_shell_v22_css():
    return FileResponse(WEB/'flowpass_unified_shell_v22.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_unified_shell_v22.js')
def flowpass_unified_shell_v22_js():
    return FileResponse(WEB/'flowpass_unified_shell_v22.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_prismatic_v21.css')
def flowpass_prismatic_v21_css():
    return FileResponse(WEB/'flowpass_prismatic_v21.css',media_type='text/css',headers={'Cache-Control':'public, max-age=300'})

@app.get('/flowpass_prismatic_v21.js')
def flowpass_prismatic_v21_js():
    return FileResponse(WEB/'flowpass_prismatic_v21.js',media_type='application/javascript',headers={'Cache-Control':'public, max-age=300'})

@app.get('/premium.css')
def premium_css():return FileResponse(WEB/'premium.css',media_type='text/css')
@app.get('/prismatic_glass.css')
def prismatic_glass_css():return FileResponse(WEB/'prismatic_glass.css',media_type='text/css')
@app.get('/prismatic_glass.js')
def prismatic_glass_js():return FileResponse(WEB/'prismatic_glass.js',media_type='application/javascript')
@app.get('/prismatic_ui_v24.css')
def prismatic_ui_v24_css():return FileResponse(WEB/'prismatic_ui_v24.css',media_type='text/css')
@app.get('/prismatic_ui_v24.js')
def prismatic_ui_v24_js():return FileResponse(WEB/'prismatic_ui_v24.js',media_type='application/javascript')
@app.get('/cookie_auth_v044.js')
def cookie_auth_script():return FileResponse(WEB/'cookie_auth_v044.js',media_type='application/javascript',headers={'Cache-Control':'no-store'})
@app.get('/premium_online.js')
def premium_online_js():return FileResponse(WEB/'premium_online.js',media_type='application/javascript',headers={'Cache-Control':'no-cache, must-revalidate'})
@app.get('/demo-clasica')
@app.get('/demo-premium')
def classic():return FileResponse(WEB/'demo_v08.html')
@app.get('/pedido/{slug}')
def guest(slug:str):return FileResponse(WEB/'pedido.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/espera/{slug}')
def pantalla(slug:str):return FileResponse(WEB/'espera.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/piloto')
def pilot_guide():return FileResponse(WEB/'piloto.html')
@app.get('/platform')
def platform():return FileResponse(WEB/'platform.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/platform/control')
@app.get('/platform/console')
def commercial_dashboard():return FileResponse(WEB/'business_control.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})

@app.get('/platform/licenses')
def license_dashboard():return FileResponse(WEB/'commercial_console.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/platform/plans')
def platform_plan_page():return FileResponse(WEB/'platform_plans.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/inventario')
def inventory_dashboard():return FileResponse(WEB/'inventario.html')
@app.get('/planes')
def commercial_page():return FileResponse(WEB/'planes.html',headers={'Cache-Control':'no-store, max-age=0, must-revalidate'})
@app.get('/manifest.webmanifest')
def manifest():return FileResponse(WEB/'manifest.webmanifest')
@app.get('/instalar')
def install_page():return FileResponse(WEB/'instalar.html')
@app.get('/sin-conexion')
def offline_page():return FileResponse(WEB/'offline.html',headers={'Cache-Control':'no-cache'})
@app.get('/offline.js')
def offline_script():return FileResponse(WEB/'offline.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})
@app.get('/offline_store_v53.js')
def offline_store_v53():return FileResponse(WEB/'offline_store_v53.js',media_type='application/javascript',headers={'Cache-Control':'no-cache, must-revalidate'})
@app.get('/sw.js')
def worker():return FileResponse(WEB/'sw.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})
@app.get('/privacidad')
def privacy():return FileResponse(WEB/'privacidad.html')
@app.get('/terminos')
def terms():return FileResponse(WEB/'terminos.html')

def backup_once():
    mirror=os.getenv('MESA_BACKUP_MIRROR_DIR','').strip()
    return create_backup(DB, TRACK_KEY_FILE, MEDIA, BACKUPS,
                         retention=max(2,int(os.getenv('MESA_BACKUP_RETENTION','14'))),
                         mirror_dir=Path(mirror) if mirror else None)

def backup_loop():
    # La primera copia se realiza sin bloquear el arranque del piloto.
    # En producción ya se verifica una copia externa ANTES de abrir el servicio.
    if operating_mode()!='production':
        try: backup_once()
        except Exception as exc: print('Error de respaldo Mesa Lista:',exc,flush=True)
    while True:
        time.sleep(24*3600)
        try: backup_once()
        except Exception as exc: print('Error de respaldo Mesa Lista:',exc,flush=True)

@app.get('/api/platform/backups/status')
def backup_status(req:Request):
    platform_auth(req)
    state=BACKUPS/'backup_status.json'
    if not state.is_file():return {'status':'sin respaldo comprobado'}
    try:return {'status':'verificado',**json.loads(state.read_text(encoding='utf-8'))}
    except (ValueError,OSError):return {'status':'sin respaldo comprobado'}

@app.post('/api/platform/backups/run')
def backup_now(req:Request):
    platform_auth(req)
    try:
        return {'status':'verificado',**backup_once()}
    except (OSError,ValueError,sqlite3.Error,RuntimeError) as exc:
        fail(503,'No se pudo completar el respaldo: '+str(exc))

app.state.ws_connections=defaultdict(set)
app.state.ws_tokens={}
@app.on_event('startup')
def startup():
    # Un servicio comercial en Render nunca puede arrancar en modo piloto.
    # Si faltan los secretos de producción o el backup externo, fallar cerrado.
    if os.getenv('RENDER_SERVICE_ID') and operating_mode() != 'production':
        raise RuntimeError('KiosTap Render requiere MESA_PRODUCTION=1 y respaldo externo verificado')
    verify_production_config(DATA)
    if operating_mode() == 'production':
        from security_controls import verify_public_launch_prerequisites
        verify_public_launch_prerequisites(os.environ)
    if operating_mode()=='production':
        # No recibir pedidos si no existe prueba de que podremos recuperarlos.
        # Si S3 falla o las credenciales no funcionan, el despliegue falla aquí.
        result=backup_once()
        if result.get('remote',{}).get('status')!='verificado':
            raise RuntimeError('No se verificó el primer respaldo externo')
    if os.getenv('MESA_ENABLE_DAILY_BACKUPS','1')=='1':
        threading.Thread(target=backup_loop,daemon=True,name='mesa-daily-backup').start()

@app.get('/kiostap-logo-official-64.png')
def kiostap_official_logo():
    return FileResponse(WEB/'kiostap-logo-official-64.png',media_type='image/png',headers={'Cache-Control':'public, max-age=3600'})

@app.get('/kiostap-logo-symbol.jpg')
def official_brand_symbol():
    return FileResponse(WEB/'kiostap-logo-symbol.jpg',media_type='image/jpeg',headers={'Cache-Control':'public, max-age=3600'})

# One brand source for Safari, Home Screen and installable PWA.
# The official KiosTap PNG already ships with the repository. Generate the
# platform-required resolutions with Pillow, which is a pinned dependency.
@lru_cache(maxsize=18)
def kiostap_icon_asset(size:int, maskable:bool=False, format:str='PNG')->bytes:
    if size not in (32,48,180,192,256,512):
        raise HTTPException(404,'Ícono no disponible')
    with Image.open(WEB/'kiostap-logo-official-64.png') as source:
        brand=source.convert('RGBA')
    # Keep the entire trademark within a mint-safe background. Maskable icons
    # have a 68% safe area, so launchers cannot clip the logo.
    target=round(size*(0.68 if maskable else 0.89))
    brand=ImageOps.contain(brand,(target,target),method=Image.Resampling.LANCZOS)
    canvas=Image.new('RGBA',(size,size),(239,252,245,255))
    canvas.alpha_composite(brand,((size-brand.width)//2,(size-brand.height)//2))
    output=io.BytesIO()
    if format=='ICO':
        canvas.save(output,format='ICO',sizes=[(16,16),(32,32),(48,48)])
    else:
        canvas.save(output,format='PNG',optimize=True)
    return output.getvalue()

def _brand_icon_response(size:int, maskable:bool=False, fmt:str='PNG'):
    content=kiostap_icon_asset(size,maskable,fmt)
    return Response(content=content,
        media_type='image/x-icon' if fmt=='ICO' else 'image/png',
        headers={'Cache-Control':'public, max-age=3600'})

@app.get('/favicon.ico')
def kiostap_favicon():
    return _brand_icon_response(256,fmt='ICO')

@app.get('/apple-touch-icon.png')
def kiostap_apple_icon():
    return _brand_icon_response(180)

@app.get('/kiostap-icon-maskable-512.png')
def kiostap_maskable_icon():
    return _brand_icon_response(512,maskable=True)

@app.get('/kiostap-icon-{size}.png')
def kiostap_pwa_icon(size:int):
    return _brand_icon_response(size)

@app.get('/icon-{size}.png')
def icons(size:int):
    if size not in (192,512):fail(404,'No existe')
    # Old manifests may still be cached: return the correct brand there too.
    return _brand_icon_response(size)

# FlowPass se integra sin modificar rutas existentes de pedidos/caja/cocina.
from commercial_plans import attach_commercial_plans
(read_commercial_plan, require_flowpass_member, require_flowpass_tier,
 verify_flowpass_staff_add, assign_flowpass_staff, sync_flowpass_seats,
 verify_kiosk_staff_add,assign_kiosk_staff,sync_kiosk_seats) = attach_commercial_plans(
 app,connection,require_business,platform_auth,audit,now)
from feature_access import attach_feature_access
require_flowpass_license, flowpass_license_status = attach_feature_access(app,connection,require_business,platform_auth,audit,now)
from activation_codes import attach_activation_codes
attach_activation_codes(app,connection,require_business,platform_auth,audit,now)
from commercial_console import attach_commercial_console
attach_commercial_console(app,connection,platform_auth)
from flowpass_module import attach_flowpass
attach_flowpass(app,connection,require_flowpass_member,public_business,audit,now,TRACK_KEY,WEB,PUBLIC_BASE_URL,require_flowpass_license)

# Preview: only explicit local development may register the synthetic-only UI.
# Never expose this interface on Render or in MESA_PRODUCTION environments.
from flowpass_health_demo import attach_flowpass_health_demo
attach_flowpass_health_demo(
    app, require_login, WEB, mode=operating_mode(),
    flag=os.getenv('FLOWPASS_HEALTH_DEMO', '0'),
    hosted=bool(os.getenv('RENDER_SERVICE_ID') or os.getenv('RENDER_EXTERNAL_URL')),
    roster_json=os.getenv('FLOWPASS_HEALTH_DEMO_ACTORS_JSON', ''),
)

# FlowPass has a standalone till; never route it through KiosTap orders/shift.
from flowpass_finance import attach_flowpass_finance
attach_flowpass_finance(app,connection,require_flowpass_member,require_flowpass_license,audit,now,require_flowpass_tier)

from flowpass_appointments import attach_flowpass_appointments
attach_flowpass_appointments(app,connection,require_flowpass_member,require_flowpass_license,audit,now)

from flowpass_public_booking import attach_public_booking
attach_public_booking(app,connection,public_business,require_flowpass_license,audit,now,WEB)
from flowpass_reminders import attach_flowpass_reminders
attach_flowpass_reminders(app,connection,require_flowpass_member,require_flowpass_license,audit,now)

# v0.30: admin-only plan management routes
from plan_catalog_admin import attach_plan_management
attach_plan_management(app,connection,platform_auth)

# v0.32 - administrator-only finances, dossiers and alerts.
from business_control import attach_business_control
attach_business_control(app, connection, platform_auth, audit, now)

attach_restaurant(app,connection,require_business,public_business,audit,now,order_json,snapshot_lines,OrderLine,send_live,TRACK_KEY,BUSINESS_TIMEZONE,WEB)
attach_qr_settings(app,connection,require_business,audit)
attach_finance(app,connection,require_business,audit,now,BUSINESS_TIMEZONE,TRACK_KEY)
attach_operational_print(app,connection,require_business,employee_sections,order_json,WEB)

@app.get("/restaurant_ui.js")
def restaurant_ui():return FileResponse(WEB/"restaurant_ui.js",media_type="application/javascript")


import sys as _sys
from service_workflow import attach as attach_service_workflow
attach_service_workflow(_sys.modules[__name__])
