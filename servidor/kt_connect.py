"""Internal accounts are separate from business memberships. Deny by default."""
import json
import secrets
import time
from contextlib import contextmanager
from uuid import uuid4
from fastapi import Request, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, EmailStr

class Grants(BaseModel):
    create: bool = Field(False, strict=True)
    message: bool = Field(False, strict=True)
    activate: bool = Field(False, strict=True)
    businesses: list[str] = Field(default_factory=list, max_length=500)

class Contact(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr

class Worker(Contact):
    grants: Grants

class Owner(Contact):
    business_name: str = Field(min_length=2,max_length=100)
    slug: str = Field(pattern=r'^[a-z0-9][a-z0-9-]{2,50}$')

class Enrollment(BaseModel):
    invitation: str = Field(min_length=40,max_length=80)
    password: str = Field(min_length=12,max_length=128)

class Message(BaseModel):
    body: str = Field(min_length=1,max_length=4000)

def deny():
    raise HTTPException(403,'No tienes acceso a esta operación de Connect.')

def authorize(db,actor,action=None,bid=None):
    uid=actor['id']
    row=db.execute('SELECT active,is_platform_admin FROM users WHERE id=?',(uid,)).fetchone()
    if not row or not row['active']:
        deny()
    if bid is not None and not db.execute('SELECT 1 FROM businesses WHERE id=? AND active=1',(bid,)).fetchone():
        deny()
    if row['is_platform_admin'] and actor.get('is_platform_admin'):
        return dict(create=True,message=True,activate=True,admin=True)
    user=db.execute('SELECT * FROM connect_team WHERE uid=? AND enabled=1',(uid,)).fetchone()
    if row['is_platform_admin'] or not user or (action and not user[action]):
        deny()
    if bid is not None and not db.execute('SELECT 1 FROM connect_scope WHERE uid=? AND bid=?',(uid,bid)).fetchone():
        deny()
    return {k:bool(user[k]) for k in ('create','message','activate')}

def event(db,actor,kind,target,now):
    db.execute('INSERT INTO connect_events(actor,kind,target,created) VALUES(?,?,?,?)',
               (actor,kind,target,now()))

def set_grants(db,uid,g):
    ids=set(g.businesses)
    for bid in ids:
        if not db.execute('SELECT 1 FROM businesses WHERE id=? AND active=1',(bid,)).fetchone():
            raise HTTPException(422,'Revisa los negocios asignados.')
    db.execute('''INSERT INTO connect_team(uid,"create",message,activate,enabled) VALUES (?,?,?,?,1)
         ON CONFLICT(uid) DO UPDATE SET "create"=excluded."create",message=excluded.message,
         activate=excluded.activate''',(uid,g.create,g.message,g.activate))
    db.execute('DELETE FROM connect_scope WHERE uid=?',(uid,))
    db.executemany('INSERT INTO connect_scope VALUES(?,?)',[(uid,b) for b in ids])

def attach_connect(app,connection,require_login,platform_auth,audit,now,web,new_hash,digest):
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS connect_team(
          uid TEXT PRIMARY KEY REFERENCES users(id), "create" INTEGER NOT NULL,
          message INTEGER NOT NULL,activate INTEGER NOT NULL,enabled INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS connect_scope(
          uid TEXT REFERENCES connect_team(uid) ON DELETE CASCADE,
          bid TEXT REFERENCES businesses(id) ON DELETE CASCADE,PRIMARY KEY(uid,bid));
        CREATE TABLE IF NOT EXISTS connect_invites(
          id TEXT PRIMARY KEY,token TEXT UNIQUE NOT NULL,actor TEXT NOT NULL REFERENCES users(id),
          kind TEXT NOT NULL,email TEXT UNIQUE NOT NULL,payload TEXT NOT NULL,expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS connect_events(
          id INTEGER PRIMARY KEY,actor TEXT NOT NULL,kind TEXT NOT NULL,target TEXT NOT NULL,created TEXT NOT NULL);
        """)

    @contextmanager
    def write():
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            yield db

    @app.get('/connect')
    def page():
        return FileResponse(web/'connect.html',headers={'Cache-Control':'private, no-store'})

    @app.get('/kt-connect.js')
    def script():
        return FileResponse(web/'kt-connect.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})

    @app.get('/api/connect/me')
    def me(request:Request):
        actor=require_login(request)
        with connection() as db:
            db.execute('BEGIN')
            rights=authorize(db,actor)
            uid=actor['id']
            businesses=[dict(r) for r in db.execute("""SELECT id,name,slug FROM businesses
                WHERE active=1 AND (? OR id IN (SELECT bid FROM connect_scope WHERE uid=?)) ORDER BY name""",
                (bool(rights.get('admin')),uid))]
            result=dict(name=actor['display_name'],rights=rights,businesses=businesses)
            if rights.get('admin'):
                team=[dict(r) for r in db.execute("""SELECT t.*,u.display_name AS name,u.email FROM connect_team t
                         JOIN users u ON u.id=t.uid WHERE t.enabled=1 ORDER BY u.display_name""")]
                for t in team:
                    t['businesses']=[r[0] for r in db.execute('SELECT bid FROM connect_scope WHERE uid=?',(t['uid'],))]
                result.update(team=team,events=[dict(r) for r in db.execute("""SELECT e.kind,e.target,e.created,
                    u.display_name AS name FROM connect_events e JOIN users u ON e.actor=u.id ORDER BY e.id DESC LIMIT 40""")])
            result['pending']=[dict(r) for r in db.execute("""SELECT id,email,kind,expires FROM connect_invites
                WHERE expires>? AND (? OR actor=?) ORDER BY expires DESC""",(time.time(),bool(rights.get('admin')),uid))]
            return result

    def invite(actor,body,kind):
        token=secrets.token_urlsafe(32)
        email=str(body.email).lower()
        with write() as db:
            rights=authorize(db,actor,'create')
            if kind=='team' and not rights.get('admin'):
                deny()
            db.execute('DELETE FROM connect_invites WHERE expires<=?',(time.time(),))
            if len(body.name.strip())<2 or (kind=='owner' and len(body.business_name.strip())<2):
                raise HTTPException(422,'Escribe nombres completos.')
            if db.execute('SELECT 1 FROM users WHERE email=? UNION SELECT 1 FROM connect_invites WHERE email=?',(email,email)).fetchone():
                raise HTTPException(409,'Ya existe una cuenta o invitación para ese correo.')
            if kind=='owner' and db.execute('SELECT 1 FROM businesses WHERE slug=?',(body.slug,)).fetchone():
                raise HTTPException(409,'El identificador ya está ocupado.')
            iid=str(uuid4())
            db.execute('INSERT INTO connect_invites VALUES(?,?,?,?,?,?,?)',
                (iid,digest(token),actor['id'],kind,email,body.model_dump_json(),int(time.time())+86400))
            event(db,actor['id'],'invite_'+kind,iid,now)
        return {'invitation':token}

    @app.post('/api/connect/team')
    def worker(body:Worker,request:Request):
        return invite(platform_auth(request),body,'team')

    @app.post('/api/connect/owners')
    def owner(body:Owner,request:Request):
        return invite(require_login(request),body,'owner')

    @app.delete('/api/connect/invites/{iid}')
    def cancel(iid:str,request:Request):
        actor=require_login(request)
        with write() as db:
            rights=authorize(db,actor)
            if not db.execute('DELETE FROM connect_invites WHERE id=? AND (actor=? OR ?)',
                              (iid,actor['id'],bool(rights.get('admin')))).rowcount:
                deny()
            event(db,actor['id'],'cancel',iid,now)
        return {'ok':True}

    @app.post('/api/connect/enroll')
    def enroll(body:Enrollment,request:Request):
        if request.headers.get('X-KT-Connect')!='1' or request.headers.get('sec-fetch-site','same-origin')!='same-origin':
            deny()
        if len(body.password.strip())<12:
            raise HTTPException(422,'Usa al menos 12 caracteres.')
        with write() as db:
            row=db.execute('SELECT * FROM connect_invites WHERE token=? AND expires>?',
                           (digest(body.invitation),time.time())).fetchone()
            if not row:
                raise HTTPException(400,'Invitación no válida o vencida.')
            data=json.loads(row['payload'])
            actor=row['actor']
            admin=db.execute('SELECT is_platform_admin FROM users WHERE id=?',(actor,)).fetchone()[0]
            authorize(db,dict(id=actor,is_platform_admin=admin),'create')
            team=row['kind']=='team'
            if team and not admin:
                deny()
            if db.execute('SELECT 1 FROM users WHERE email=?',(row['email'],)).fetchone():
                raise HTTPException(409,'Ya existe esa cuenta.')
            uid=str(uuid4())
            db.execute('INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)',
                       (uid,row['email'],data['name'].strip(),new_hash(body.password)))
            if team:
                set_grants(db,uid,Grants(**data['grants']))
            else:
                if db.execute('SELECT 1 FROM businesses WHERE slug=?',(data['slug'],)).fetchone():
                    raise HTTPException(409,'Elige otro identificador con tu asesor.')
                bid=str(uuid4())
                db.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',
                           (bid,data['slug'],data['business_name'].strip(),now()))
                db.execute("INSERT INTO memberships(business_id,user_id,role,active) VALUES(?,?,'owner',1)",(bid,uid))
                if not admin:
                    db.execute('INSERT INTO connect_scope VALUES(?,?)',(actor,bid))
                audit(db,bid,actor,'connect_business_created',{'owner_id':uid})
            db.execute('DELETE FROM connect_invites WHERE id=?',(row['id'],))
            event(db,actor,'enroll_'+row['kind'],uid,now)
            return dict(team=team,email=row['email'])

    @app.put('/api/connect/team/{uid}')
    def grants(uid:str,body:Grants,request:Request):
        admin=platform_auth(request)
        with write() as db:
            if not db.execute('SELECT 1 FROM connect_team WHERE uid=? AND enabled=1',(uid,)).fetchone():
                deny()
            set_grants(db,uid,body)
            if not body.create:
                db.execute('DELETE FROM connect_invites WHERE actor=?',(uid,))
            event(db,admin['id'],'permissions',uid,now)
        return {'ok':True}

    @app.delete('/api/connect/team/{uid}')
    def revoke(uid:str,request:Request):
        admin=platform_auth(request)
        with write() as db:
            if not db.execute('UPDATE connect_team SET enabled=0 WHERE uid=? AND enabled=1',(uid,)).rowcount:
                deny()
            db.execute('DELETE FROM connect_invites WHERE actor=?',(uid,))
            db.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
            db.execute('UPDATE users SET active=0 WHERE id=? AND is_platform_admin=0',(uid,))
            event(db,admin['id'],'revoke',uid,now)
        return {'ok':True}

    @app.get('/api/connect/{bid}/messages')
    def thread(bid:str,request:Request):
        actor=require_login(request)
        with connection() as db:
            db.execute('BEGIN')
            authorize(db,actor,'message',bid)
            return [dict(r) for r in db.execute("""SELECT sender_role,body,created_at FROM platform_messages
                WHERE business_id=? ORDER BY created_at DESC LIMIT 60""",(bid,))][::-1]

    @app.post('/api/connect/{bid}/messages')
    def send(bid:str,body:Message,request:Request):
        actor=require_login(request)
        with write() as db:
            authorize(db,actor,'message',bid)
            if not body.body.strip():
                raise HTTPException(422,'Escribe un mensaje.')
            mid=str(uuid4())
            db.execute("""INSERT INTO platform_messages(id,business_id,sender_role,sender_user_id,body,created_at)
                VALUES(?,?,'platform',?,?,?)""",(mid,bid,actor['id'],body.body.strip(),now()))
            event(db,actor['id'],'message',bid,now)
            audit(db,bid,actor['id'],'connect_message',{'message_id':mid})
        return {'ok':True}
