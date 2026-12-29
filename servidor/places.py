"""Owner-published places and receipt-bound ratings for the public directory."""
import hashlib, hmac, os
import base64, io, json
from datetime import date, datetime
from zoneinfo import ZoneInfo
from PIL import Image, ImageOps
from fastapi.responses import Response
from typing import Literal
from fastapi import Request, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from commercial_plans import PLANS
from feature_access import licensed


ZONE = ZoneInfo(os.getenv("MESA_BUSINESS_TIMEZONE", "America/Mexico_City"))
CLOCK = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class Hours(BaseModel):
    start: str = Field(pattern=CLOCK)
    end: str = Field(pattern=CLOCK)


class Marketing(BaseModel):
    week: list[Hours | None] = Field(default_factory=lambda: [None]*7, min_length=7, max_length=7)
    active: bool = False
    reminders: bool = True
    message: str = Field(default="", max_length=145)
    coupon: str = Field(default="", max_length=24)
    expires: date | None = None
    audience: Literal["all","members","new"] = "all"
    radius: Literal[100,250,500] = 250
    image: str | None = Field(default=None, max_length=700000)


def clean_image(value):
    try:
        raw=base64.b64decode(value,validate=True)
        with Image.open(io.BytesIO(raw),formats=["JPEG","PNG","WEBP"]) as picture:
            if picture.width*picture.height>5000000:
                raise ValueError()
            picture.thumbnail((960,720))
            out=io.BytesIO()
            ImageOps.exif_transpose(picture).convert("RGB").save(out,"WEBP",quality=82)
            return out.getvalue()
    except (ValueError,OSError,Image.DecompressionBombError):
        raise HTTPException(422,"Elige una imagen JPG, PNG o WebP más pequeña.")


class Place(BaseModel):
    address: str = Field(min_length=3, max_length=160)
    category: str = Field(min_length=2, max_length=48)
    lat: float = Field(ge=-85, le=85, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)
    menu: bool
    queue: bool
    booking: bool
    marketing: Marketing | None = None


class Rating(BaseModel):
    kind: Literal['order', 'ticket', 'booking']
    receipt: str = Field(min_length=1, max_length=100)
    token: str = Field(min_length=24, max_length=256)
    attention: int = Field(strict=True, ge=1, le=5)
    quality: int = Field(strict=True, ge=1, le=5)
    speed: int = Field(strict=True, ge=1, le=5)


def attach_places(app, connection, require_business, public_business, audit, now, key, web):
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS kt_places(
          business_id TEXT PRIMARY KEY REFERENCES businesses(id) ON DELETE CASCADE,
          address TEXT NOT NULL, category TEXT NOT NULL, lat REAL NOT NULL, lng REAL NOT NULL,
          menu INTEGER NOT NULL, queue INTEGER NOT NULL, booking INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS kt_marketing(
          business_id TEXT PRIMARY KEY REFERENCES kt_places(business_id) ON DELETE CASCADE,
          config TEXT NOT NULL, picture BLOB);
        CREATE TABLE IF NOT EXISTS kt_ratings(
          business_id TEXT NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
          kind TEXT NOT NULL, source_id TEXT NOT NULL, attention INTEGER NOT NULL,
          quality INTEGER NOT NULL, speed INTEGER NOT NULL, created_at TEXT NOT NULL,
          PRIMARY KEY(business_id,kind,source_id));
        """)

    @app.get('/explorar')
    @app.get('/mi-local')
    def directory_page():
        return FileResponse(web/'places.html', headers={'Cache-Control':'no-store'})

    @app.get('/explore.js')
    def explore_script():
        return FileResponse(web/'explore.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})

    @app.get('/install-client.js')
    def install_script():
        return FileResponse(web/'install-client.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})

    @app.get('/cliente.webmanifest')
    def client_manifest():
        return FileResponse(web/'cliente.webmanifest',media_type='application/manifest+json')

    @app.get('/valoracion.js')
    def rating_script():
        return FileResponse(web/'valoracion.js',media_type='application/javascript',headers={'Cache-Control':'no-store'})

    def capabilities(db,bid):
        b=db.execute("SELECT active,subscription FROM businesses WHERE id=?",(bid,)).fetchone()
        plan=db.execute("SELECT plan,status,paid_until FROM commercial_licenses WHERE business_id=?",(bid,)).fetchone()
        if plan:
            features=PLANS.get(plan['plan'],{}) if licensed(plan['status'],plan['paid_until'],b['active']) else {}
            orders=features.get('orders')
            flow=features.get('flowpass')
        else:
            orders=b['active'] and (os.getenv('MESA_PRODUCTION')!='1' or os.getenv('MESA_ALLOW_LEGACY_ORDERS')=='1')
            ent=db.execute("SELECT status,paid_until FROM feature_entitlements WHERE business_id=? AND feature='flowpass'",(bid,)).fetchone()
            flow=ent and licensed(ent['status'],ent['paid_until'],b['active'])
        menu=orders and b['subscription'] not in ('flowpass_only','past_due','cancelled')
        return dict(menu=bool(menu),queue=bool(flow),booking=bool(flow))

    def stats(db,bid):
        # Exclude returned purchases even if a refund was registered after the review.
        rows=db.execute("""SELECT r.kind,COUNT(*) n,AVG(r.attention) attention,
           AVG(r.quality) quality,AVG(r.speed) speed FROM kt_ratings r
           LEFT JOIN orders o ON r.kind='order' AND o.id=r.source_id AND o.business_id=r.business_id
           LEFT JOIN fp_sales s ON r.kind='service' AND s.id=r.source_id AND s.business_id=r.business_id
           WHERE r.business_id=? AND ((o.status='delivered' AND o.refunded_at IS NULL)
             OR s.status='paid') GROUP BY r.kind""",(bid,)).fetchall()
        return [dict(row) for row in rows]

    def marketing(db,bid,owner=False):
        row=db.execute("SELECT config,picture IS NOT NULL FROM kt_marketing WHERE business_id=?",(bid,)).fetchone()
        data=json.loads(row[0]) if row else Marketing().model_dump(mode="json",exclude={"image"})
        data.update(hasImage=bool(row and row[1]), zone=ZONE.key)
        if not owner and (not data['active'] or (data['expires'] and data['expires']<datetime.now(ZONE).date().isoformat())):
            return {k:data[k] for k in ('week','reminders','zone')}
        return data

    @app.get('/api/places/{slug}/picture')
    def picture(slug:str):
        with connection() as db:
            row=db.execute("""SELECT p.* FROM businesses b JOIN kt_places p ON b.id=p.business_id
                WHERE b.slug=? AND b.active=1""",(slug,)).fetchone()
            if row:
                bid=row['business_id']
                if marketing(db,bid).get('hasImage') and any(row[k] and ok for k,ok in capabilities(db,bid).items()):
                    data=db.execute("SELECT picture FROM kt_marketing WHERE business_id=?",(bid,)).fetchone()
                    if data and data[0]:
                        return Response(data[0],media_type="image/webp",headers={"Cache-Control":"no-store"})
        raise HTTPException(404,"Promoción no disponible.")

    @app.get('/api/places')
    def directory():
        result=[]
        with connection() as db:
            for p in db.execute("""SELECT b.slug,b.name,b.logo,p.* FROM kt_places p JOIN businesses b
                    ON b.id=p.business_id WHERE b.active=1 ORDER BY b.name COLLATE NOCASE"""):
                item=dict(p)
                bid=item.pop('business_id')
                allowed=capabilities(db,bid)
                for k in allowed:
                    item[k]=bool(item[k] and allowed[k])
                if any(item[k] for k in allowed):
                    item['marketing']=marketing(db,bid)
                    item['ratings']=stats(db,bid)
                    result.append(item)
        return result

    route='/api/businesses/{bid}/place'

    @app.get(route)
    def settings(bid:str,request:Request):
        require_business(request,bid,('owner',))
        with connection() as db:
            row=db.execute('SELECT * FROM kt_places WHERE business_id=?',(bid,)).fetchone()
            return dict(marketing=marketing(db,bid,True),place=dict(row) if row else None,allowed=capabilities(db,bid),ratings=stats(db,bid))

    @app.put(route)
    def publish(bid:str,body:Place,request:Request):
        u,_=require_business(request,bid,('owner',))
        m=body.marketing
        if m and m.active and not m.message.strip():
            raise HTTPException(422,'Escribe el mensaje de la promoción.')
        if m and m.active and m.expires and m.expires<datetime.now(ZONE).date():
            raise HTTPException(422,'Selecciona una fecha vigente.')
        image=clean_image(m.image) if m and m.image else None
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            allowed=capabilities(db,bid)
            selected=[k for k in allowed if getattr(body,k)]
            if not selected or not all(allowed[k] for k in selected):
                raise HTTPException(422,'Selecciona al menos un servicio activo de tu plan.')
            if len(body.address.strip())<3 or len(body.category.strip())<2:
                raise HTTPException(422,'Revisa la dirección y el giro.')
            db.execute("""INSERT INTO kt_places VALUES(?,?,?,?,?,?,?,?)
              ON CONFLICT(business_id) DO UPDATE SET address=excluded.address,
              category=excluded.category,lat=excluded.lat,lng=excluded.lng,
              menu=excluded.menu,queue=excluded.queue,booking=excluded.booking""",
              (bid,body.address.strip(),body.category.strip(),body.lat,body.lng,body.menu,body.queue,body.booking))
            if m:
                db.execute("""INSERT INTO kt_marketing VALUES(?,?,?)
                  ON CONFLICT(business_id) DO UPDATE SET config=excluded.config,
                  picture=CASE WHEN ? THEN kt_marketing.picture ELSE excluded.picture END""",
                  (bid,m.model_dump_json(exclude={'image'}),image,m.image is None))
            audit(db,bid,u['id'],'place_published',{'services':selected})
        return {'ok':True}

    @app.delete(route)
    def unpublish(bid:str,request:Request):
        u,_=require_business(request,bid,('owner',))
        with connection() as db:
            db.execute('DELETE FROM kt_marketing WHERE business_id=?',(bid,))
            db.execute('DELETE FROM kt_places WHERE business_id=?',(bid,))
            audit(db,bid,u['id'],'place_unpublished',{})
        return {'ok':True}

    @app.post('/api/flowpass/public/{slug}/rating',status_code=201)
    def rate(slug:str,body:Rating):
        bid=public_business(slug)['id']
        oid=body.receipt
        kind='order' if body.kind=='order' else 'service'
        with connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if kind=='order':
                row=db.execute("""SELECT tracking_hash FROM orders WHERE id=? AND business_id=?
                  AND public_order=1 AND paid_at IS NOT NULL AND status='delivered'
                  AND split_at IS NULL AND refunded_at IS NULL""",(oid,bid)).fetchone()
            elif body.kind=='booking':
                row=db.execute("""SELECT public_token_hash,ticket_id FROM fp_appointments
                  WHERE id=? AND business_id=? AND status='checked_in'""",(oid,bid)).fetchone()
            else:
                row=db.execute('SELECT token_hash,id FROM flowpass_tickets WHERE id=? AND business_id=?',(oid,bid)).fetchone()
            proof=hashlib.sha256((key if body.kind=='ticket' else b'')+body.token.encode()).hexdigest()
            if not row or not row[0] or not hmac.compare_digest(row[0],proof):
                raise HTTPException(403,'Se necesita un comprobante válido de una compra completada.')
            if kind=='service':
                sale=db.execute("""SELECT s.id FROM fp_sales s JOIN flowpass_tickets t
                    ON t.id=s.ticket_id AND s.business_id=t.business_id
                    WHERE s.business_id=? AND t.id=? AND t.status='done' AND s.status='paid'""",
                    (bid,row[1])).fetchone()
                if not sale:
                    raise HTTPException(422,'Podrás valorar cuando el servicio esté finalizado y pagado.')
                oid=sale[0]
            cur=db.execute("""INSERT INTO kt_ratings VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(business_id,kind,source_id) DO NOTHING""",
                (bid,kind,oid,body.attention,body.quality,body.speed,now()))
            if not cur.rowcount:
                raise HTTPException(409,'Ya registramos tu valoración. ¡Gracias!')
        return {'ok':True}
