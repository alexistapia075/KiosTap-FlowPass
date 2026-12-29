"""Self-service session controls. Administrator MFA remains separate."""
import base64, hashlib, hmac, io, json, secrets, time
from contextlib import contextmanager
from urllib.parse import quote

import qrcode
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import admin_mfa as totp


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class Confirm(BaseModel):
    code: str = Field(min_length=6, max_length=6)
    setup_id: str = Field(min_length=20, max_length=80)


class Disable(Password):
    code: str = Field(min_length=6, max_length=20)


def install(connection):
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS shield_factor(
          uid TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          sealed TEXT NOT NULL, last_step INTEGER NOT NULL, backups TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shield_setup(
          uid TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
          sid TEXT NOT NULL REFERENCES sessions(token_hash) ON DELETE CASCADE,
          setup_id TEXT NOT NULL, expires INTEGER NOT NULL, sealed TEXT NOT NULL, backups TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shield_events(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          sid TEXT UNIQUE NOT NULL, public_id TEXT UNIQUE NOT NULL, device TEXT NOT NULL,
          started INTEGER NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS shield_user_events ON shield_events(uid,seq);
        """)
        # Pre-upgrade sessions remain revocable without inventing a device name.
        for row in db.execute("""SELECT s.* FROM sessions s LEFT JOIN shield_events e
                              ON s.token_hash=e.sid WHERE e.sid IS NULL AND s.expires_at>?""",(time.time(),)).fetchall():
            record(db,row['user_id'],row['token_hash'],None,row['expires_at']-43200)


def record(db,uid,sid,request,started=None):
    device='Sesión anterior'
    if request is not None:
        agent=request.headers.get('user-agent','')[:600]
        system=next((label for term,label in [('iPhone','iPhone'),('iPad','iPad'),('Android','Android'),
                    ('Windows','Windows'),('Macintosh','Mac'),('Linux','Linux')] if term in agent),'Otro sistema')
        browser=next((label for term,label in [('Edg','Edge'),('Firefox','Firefox'),('FxiOS','Firefox'),
                      ('Chrome','Chrome'),('CriOS','Chrome'),('Safari','Safari')] if term in agent),'Navegador')
        device=browser+' · '+system
    db.execute('INSERT INTO shield_events(uid,sid,public_id,device,started) VALUES(?,?,?,?,?)',
               (uid,sid,secrets.token_urlsafe(18),device,started or int(time.time())))
    db.execute('DELETE FROM shield_events WHERE started<?',(int(time.time())-30*86400,))


def recovery_hash(code):
    return hashlib.sha256(('shield-recovery:'+code.upper()).encode()).hexdigest()


def match_step(sealed,key,uid,code,last):
    if len(code)!=6 or not code.isascii() or not code.isdecimal():
        return None
    secret=totp.unseal(sealed,key,'shield:'+uid)
    current=int(time.time()//totp.STEP)
    for step in (current,current-1,current+1):
        if step>last and hmac.compare_digest(totp.code_for_step(secret,step),code):
            return step
    return None


def verify(db,uid,code,key):
    """Caller holds BEGIN IMMEDIATE, including when consuming a backup."""
    row=db.execute('SELECT * FROM shield_factor WHERE uid=?',(uid,)).fetchone()
    if not row:
        return False
    step=match_step(row['sealed'],key,uid,code,row['last_step'])
    if step is not None:
        db.execute('UPDATE shield_factor SET last_step=? WHERE uid=?',(step,uid))
        return True
    backups=json.loads(row['backups'])
    value=recovery_hash(code)
    if value not in backups:
        return False
    backups.remove(value)
    db.execute('UPDATE shield_factor SET backups=? WHERE uid=?',(json.dumps(backups),uid))
    return True


def attach(app,connection,require_login,session_token,digest,check_hash,key,web):
    @contextmanager
    def authenticated(request,write=False):
        uid=require_login(request)['id']
        sid=digest(session_token(request))
        with connection() as db:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            user=db.execute("""SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id
              WHERE u.id=? AND u.active=1 AND s.token_hash=? AND s.expires_at>?""",(uid,sid,time.time())).fetchone()
            if not user:
                raise HTTPException(401,'Vuelve a iniciar sesión.')
            yield db,uid,sid,user

    def owner(db,uid,user):
        return not user['is_platform_admin'] and bool(db.execute(
            "SELECT 1 FROM memberships WHERE user_id=? AND role='owner' AND active=1",(uid,)).fetchone())

    def password_ok(user,password):
        if not check_hash(password,user['password_hash']):
            raise HTTPException(403,'Revisa tu contraseña.')

    @app.get('/seguridad')
    def page():
        return FileResponse(web/'shield.html',headers={'Cache-Control':'private, no-store'})

    @app.get('/shield.js')
    def script():
        return FileResponse(web/'shield.js',media_type='application/javascript',headers={'Cache-Control':'no-store'})

    @app.get('/api/account/security')
    def summary(request:Request):
        with authenticated(request) as (db,uid,sid,user):
            factor=db.execute('SELECT backups FROM shield_factor WHERE uid=?',(uid,)).fetchone()
            events=db.execute("""SELECT e.seq,e.public_id,e.started,e.device,e.sid=? AS current,
                s.expires_at, e.reviewed FROM shield_events e LEFT JOIN sessions s
                ON e.sid=s.token_hash AND s.user_id=e.uid AND s.expires_at>?
                WHERE e.uid=? AND (s.token_hash IS NOT NULL OR e.seq IN
                (SELECT seq FROM shield_events WHERE uid=? ORDER BY seq DESC LIMIT 12))
                ORDER BY e.seq DESC""",(sid,time.time(),uid,uid)).fetchall()
            return dict(email=user['email'],owner=owner(db,uid,user),enabled=bool(factor),
                        admin=bool(user['is_platform_admin']),remaining=len(json.loads(factor['backups'])) if factor else 0,
                        events=[dict(r) for r in events])

    @app.get('/api/account/security/alerts')
    def alerts(request:Request):
        with authenticated(request) as (db,uid,sid,user):
            row=db.execute("""SELECT seq,device,started FROM shield_events WHERE uid=? AND reviewed=0
              AND seq>(SELECT seq FROM shield_events WHERE sid=?) ORDER BY seq DESC LIMIT 1""",(uid,sid)).fetchone()
            return {'latest':dict(row) if row else None}

    @app.post('/api/account/security/review/{seq}')
    def reviewed(seq:int,request:Request):
        with authenticated(request,True) as (db,uid,sid,user):
            db.execute('UPDATE shield_events SET reviewed=1 WHERE uid=? AND seq<=?',(uid,seq))
        return {'ok':True}

    @app.post('/api/account/security/revoke/{target}')
    def revoke(target:str,request:Request):
        with authenticated(request,True) as (db,uid,sid,user):
            if target=='others':
                db.execute('DELETE FROM sessions WHERE user_id=? AND token_hash<>?',(uid,sid))
            else:
                n=db.execute("""DELETE FROM sessions WHERE user_id=? AND token_hash<>? AND token_hash IN
                    (SELECT sid FROM shield_events WHERE uid=? AND public_id=?)""",(uid,sid,uid,target)).rowcount
                if not n:
                    raise HTTPException(404,'Esta sesión no está disponible.')
        return {'ok':True}

    @app.post('/api/account/security/setup')
    def setup(body:Password,request:Request):
        with authenticated(request,True) as (db,uid,sid,user):
            if not owner(db,uid,user) or db.execute('SELECT 1 FROM shield_factor WHERE uid=?',(uid,)).fetchone():
                raise HTTPException(403,'Configuración no disponible.')
            password_ok(user,body.password)
            secret=totp.new_secret()
            uri='otpauth://totp/KiosTap:'+quote(user['email'],safe='')+'?secret='+secret+'&issuer=KiosTap&digits=6&period=30'
            image=io.BytesIO()
            qrcode.make(uri).save(image,format='PNG')
            backups=[secrets.token_hex(8).upper() for _ in range(8)]
            setup_id=secrets.token_urlsafe(24)
            db.execute('DELETE FROM shield_setup WHERE expires<=?',(time.time(),))
            db.execute('INSERT OR REPLACE INTO shield_setup VALUES(?,?,?,?,?,?)',
                (uid,sid,setup_id,int(time.time())+600,totp.seal(secret,key(),'shield:'+uid),
                 json.dumps([recovery_hash(c) for c in backups])))
            return dict(setup_id=setup_id,secret=secret,qr=base64.b64encode(image.getvalue()).decode(),backups=backups)

    @app.post('/api/account/security/confirm')
    def confirm(body:Confirm,request:Request):
        with authenticated(request,True) as (db,uid,sid,user):
            row=db.execute('SELECT * FROM shield_setup WHERE uid=? AND sid=? AND setup_id=? AND expires>?',
                           (uid,sid,body.setup_id,time.time())).fetchone()
            if not row or not owner(db,uid,user):
                raise HTTPException(409,'Inicia la configuración de nuevo.')
            step=match_step(row['sealed'],key(),uid,body.code,-1)
            if step is None:
                raise HTTPException(400,'Revisa el código y la hora de tu teléfono.')
            db.execute('INSERT INTO shield_factor VALUES(?,?,?,?)',(uid,row['sealed'],step,row['backups']))
            db.execute('DELETE FROM shield_setup WHERE uid=?',(uid,))
            db.execute('UPDATE sessions SET mfa_verified=1 WHERE token_hash=?',(sid,))
            db.execute('DELETE FROM sessions WHERE user_id=? AND token_hash<>?',(uid,sid))
        return {'ok':True}

    @app.post('/api/account/security/disable')
    def disable(body:Disable,request:Request):
        with authenticated(request,True) as (db,uid,sid,user):
            password_ok(user,body.password)
            if user['is_platform_admin'] or not verify(db,uid,body.code.strip(),key()):
                raise HTTPException(403,'Usa un código nuevo de tu app o de recuperación.')
            db.execute('DELETE FROM shield_factor WHERE uid=?',(uid,))
            db.execute('DELETE FROM shield_setup WHERE uid=?',(uid,))
            db.execute('DELETE FROM sessions WHERE user_id=? AND token_hash<>?',(uid,sid))
        return {'ok':True}
