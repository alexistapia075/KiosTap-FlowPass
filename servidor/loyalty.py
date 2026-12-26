"""Per-business loyalty. Source purchases stay authoritative after refunds."""
import hashlib, hmac, json, secrets, time
from typing import Literal
from fastapi import Request, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


class Tier(BaseModel):
    name: str = Field(min_length=1, max_length=28)
    spend: int = Field(strict=True, ge=1, le=10000000)
    percent: int = Field(strict=True, ge=1, le=100)


class Program(BaseModel):
    version: int = Field(strict=True, ge=0)
    active: bool
    title: str = Field(min_length=1, max_length=50)
    stamps: bool
    minimum: int = Field(strict=True, ge=0, le=1000000)
    visits: int = Field(strict=True, ge=1, le=100)
    gift: str = Field(min_length=1, max_length=90)
    points: bool
    pesos: int = Field(strict=True, ge=1, le=1000000)
    units: int = Field(strict=True, ge=1, le=10000)
    goal: int = Field(strict=True, ge=1, le=10000000)
    bonus: str = Field(min_length=1, max_length=90)
    levels: bool
    tiers: list[Tier]


class Card(BaseModel):
    secret: str = Field(pattern=r'^[0-9a-f]{64}$')


class Claim(Card):
    kind: Literal['order','booking','ticket']
    receipt: str = Field(min_length=1, max_length=100)
    token: str = Field(min_length=24, max_length=256)


class RequestCode(Card):
    reward: Literal['points','stamps','levels']


class Code(BaseModel):
    code: str = Field(pattern=r'^[0-9A-F]{10}$')


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def policy(db,bid,at=None):
    row=db.execute("""SELECT version,rules FROM kt_programs WHERE business_id=?
        AND (? IS NULL OR started<=?) ORDER BY version DESC LIMIT 1""",(bid,at,at)).fetchone()
    return dict(json.loads(row[1]),version=row[0]) if row else {'version':0,'active':False}


def purchase(db,bid,body,key):
    if body.kind=='order':
        row=db.execute("""SELECT tracking_hash,id,total_cents,paid_at FROM orders
          WHERE business_id=? AND id=? AND public_order=1 AND status='delivered'
          AND paid_at IS NOT NULL AND refunded_at IS NULL AND split_at IS NULL""",
          (bid,body.receipt)).fetchone()
    else:
        link=("JOIN fp_appointments a ON a.ticket_id=t.id AND a.business_id=t.business_id AND a.status='checked_in'"
              if body.kind=='booking' else '')
        token,ref=('a.public_token_hash','a.id') if link else ('t.token_hash','t.id')
        row=db.execute(f"""SELECT {token},s.id,s.amount_cents-s.tip_cents,s.created_at
           FROM flowpass_tickets t JOIN fp_sales s ON s.business_id=t.business_id AND s.ticket_id=t.id
           {link} WHERE t.business_id=? AND {ref}=? AND t.status='done' AND s.status='paid'
           ORDER BY s.created_at,s.id LIMIT 1""",(bid,body.receipt)).fetchone()
    proof=hashlib.sha256((key if body.kind=='ticket' else b'')+body.token.encode()).hexdigest()
    if not row or not row[0] or not hmac.compare_digest(row[0],proof) or row[2]<=0:
        raise HTTPException(403,'Se requiere una compra finalizada y pagada con comprobante válido.')
    return ('order' if body.kind=='order' else 'service',row[1],row[2],row[3])


def balance(db,bid,card,p):
    # Exclude refunded sales, even when a credit was already claimed.
    a=db.execute("""SELECT coalesce(sum(c.stamps),0),coalesce(sum(c.points),0),coalesce(sum(c.spend),0)
        FROM kt_credits c WHERE c.business_id=? AND c.card=? AND (
        (c.kind='order' AND EXISTS(SELECT 1 FROM orders o WHERE o.business_id=c.business_id
          AND o.id=c.source AND o.status='delivered' AND o.refunded_at IS NULL AND o.split_at IS NULL))
        OR (c.kind='service' AND EXISTS(SELECT 1 FROM fp_sales s WHERE s.business_id=c.business_id
          AND s.id=c.source AND s.status='paid')))""",(bid,card)).fetchone()
    used=db.execute("""SELECT coalesce(sum(stamps),0),coalesce(sum(points),0)
        FROM kt_rewards WHERE business_id=? AND card=?""",(bid,card)).fetchone()
    level=None
    if p.get('levels'):
        for t in p['tiers']:
            if a[2]>=100*t['spend']:level=t
    return dict(stamps=max(0,a[0]-used[0]),points=max(0,a[1]-used[1]),spend=a[2],level=level)


def eligible(db,bid,card,p,mode):
    if not p['active'] or not p.get(mode):
        raise HTTPException(409,'Esta modalidad está desactivada.')
    b=balance(db,bid,card,p)
    if mode=='stamps' and b['stamps']>=p['visits']:return p['gift'],p['visits'],0
    if mode=='points' and b['points']>=p['goal']:return p['bonus'],0,p['goal']
    if mode=='levels' and b['level']:
        t=b['level']
        return f"{t['name']} · {t['percent']}% de descuento",0,0
    raise HTTPException(409,'Aún no alcanzas este beneficio.')


def attach_loyalty(app,connection,require_business,public_business,audit,now,key,web):
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS kt_programs(
          business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
          version INTEGER NOT NULL,started TEXT NOT NULL,rules TEXT NOT NULL,PRIMARY KEY(business_id,version));
        CREATE TABLE IF NOT EXISTS kt_credits(
          business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
          kind TEXT NOT NULL,source TEXT NOT NULL,card TEXT NOT NULL,stamps INTEGER NOT NULL,
          points INTEGER NOT NULL,spend INTEGER NOT NULL,created TEXT NOT NULL,PRIMARY KEY(business_id,kind,source));
        CREATE INDEX IF NOT EXISTS kt_by_card ON kt_credits(business_id,card);
        CREATE TABLE IF NOT EXISTS kt_codes(
          business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
          card TEXT NOT NULL,code TEXT NOT NULL,mode TEXT NOT NULL,version INTEGER NOT NULL,expires INTEGER NOT NULL,
          PRIMARY KEY(business_id,card),UNIQUE(business_id,code));
        CREATE TABLE IF NOT EXISTS kt_rewards(
          business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
          card TEXT NOT NULL,mode TEXT NOT NULL,reward TEXT NOT NULL,stamps INTEGER NOT NULL,
          points INTEGER NOT NULL,created TEXT NOT NULL,actor TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS kt_rewards_card ON kt_rewards(business_id,card);
        """)
    owner='/api/businesses/{bid}/loyalty'
    public='/api/loyalty/{slug}'

    @app.get('/lealtad')
    @app.get('/tarjeta')
    def loyalty_page():
        return FileResponse(web/'lealtad.html',headers={'Cache-Control':'no-store'})

    @app.get(owner)
    def loyalty_admin(bid:str,request:Request):
        require_business(request,bid,('owner',))
        with connection() as db:
            stats=db.execute('SELECT count(distinct card),count(*) FROM kt_credits WHERE business_id=?',(bid,)).fetchone()
            n=db.execute('SELECT count(*) FROM kt_rewards WHERE business_id=?',(bid,)).fetchone()[0]
            return dict(program=policy(db,bid),cards=stats[0],claims=stats[1],rewards=n)

    @app.put(owner)
    def configure(bid:str,body:Program,request:Request):
        user,_=require_business(request,bid,('owner',))
        data=body.model_dump() if hasattr(body,'model_dump') else body.dict()
        tiers=data['tiers']
        if body.active and not (body.stamps or body.points or body.levels):
            raise HTTPException(422,'Elige al menos una modalidad.')
        if not all(v.strip() for v in [body.title,body.gift,body.bonus]+[t['name'] for t in tiers]):
            raise HTTPException(422,'Completa los nombres y premios.')
        if not 1<=len(tiers)<=5 or any(x['spend']>=y['spend'] or x['percent']>=y['percent'] for x,y in zip(tiers,tiers[1:])):
            raise HTTPException(422,'Usa de 1 a 5 niveles con montos y descuentos crecientes.')
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if policy(db,bid)['version']!=body.version:
                raise HTTPException(409,'Las reglas cambiaron. Actualiza antes de guardar.')
            db.execute('INSERT INTO kt_programs VALUES(?,?,?,?)',(bid,body.version+1,now(),json.dumps(data)))
            audit(db,bid,user['id'],'loyalty_configured',{'version':body.version+1,'active':body.active})
        return {'ok':True}

    @app.get(public)
    def program(slug:str):
        b=public_business(slug)
        with connection() as db:
            p=policy(db,b['id'])
            return dict(name=b['name'],program=p if p['active'] else None)

    @app.post(public+'/card')
    def read_card(slug:str,body:Card):
        bid=public_business(slug)['id']
        with connection() as db:
            card=digest(body.secret)
            found=db.execute('SELECT 1 FROM kt_credits WHERE business_id=? AND card=? LIMIT 1',(bid,card)).fetchone()
            return dict(balance(db,bid,card,policy(db,bid)),found=bool(found))

    @app.post(public+'/claim')
    def claim(slug:str,body:Claim):
        bid=public_business(slug)['id']
        card=digest(body.secret)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            kind,source,cents,paid=purchase(db,bid,body,key)
            existing=db.execute('SELECT card FROM kt_credits WHERE business_id=? AND kind=? AND source=?',(bid,kind,source)).fetchone()
            if existing:
                if existing[0]!=card:raise HTTPException(409,'El comprobante ya se usó en otra tarjeta.')
                return {'message':'Esta compra ya está en tu tarjeta.'}
            p=policy(db,bid,paid)
            if not p['active'] or not policy(db,bid)['active']:
                raise HTTPException(409,'La compra no corresponde a un periodo activo.')
            stamps=int(p['stamps'] and cents>=100*p['minimum'])
            points=cents//(100*p['pesos'])*p['units'] if p['points'] else 0
            spend=cents if p['levels'] else 0
            if not (stamps or points or spend):raise HTTPException(422,'Esta compra no alcanza el mínimo.')
            db.execute('INSERT INTO kt_credits VALUES(?,?,?,?,?,?,?,?)',(bid,kind,source,card,stamps,points,spend,now()))
            return {'message':'Compra agregada a tu tarjeta.'}

    @app.post(public+'/code')
    def generate(slug:str,body:RequestCode):
        bid=public_business(slug)['id']
        card=digest(body.secret)
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            p=policy(db,bid)
            label,_,_=eligible(db,bid,card,p,body.reward)
            code=secrets.token_hex(5).upper()
            db.execute('DELETE FROM kt_codes WHERE business_id=? AND card=?',(bid,card))
            db.execute('INSERT INTO kt_codes VALUES(?,?,?,?,?,?)',(bid,card,digest(code),body.reward,p['version'],int(time.time())+300))
            return dict(code=code,label=label)

    @app.post(owner+'/inspect')
    @app.post(owner+'/redeem')
    def redeem(bid:str,body:Code,request:Request):
        user,_=require_business(request,bid,('owner',))
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            p=policy(db,bid)
            row=db.execute('SELECT card,mode FROM kt_codes WHERE business_id=? AND code=? AND expires>? AND version=?',
                           (bid,digest(body.code),int(time.time()),p['version'])).fetchone()
            if not row:raise HTTPException(409,'Código vencido, usado o inválido. Solicita uno nuevo.')
            card,mode=row
            label,stamps,points=eligible(db,bid,card,p,mode)
            percent=balance(db,bid,card,p)['level']['percent'] if mode=='levels' else 0
            if request.url.path.endswith('/redeem'):
                db.execute('DELETE FROM kt_codes WHERE business_id=? AND card=?',(bid,card))
                db.execute('INSERT INTO kt_rewards VALUES(?,?,?,?,?,?,?,?)',(bid,card,mode,label,stamps,points,now(),user['id']))
                audit(db,bid,user['id'],'loyalty_redeemed',{'mode':mode,'label':label})
            return dict(label=label,stamps=stamps,points=points,percent=percent)
