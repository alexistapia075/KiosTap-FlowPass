"""NFC requests. Server decides eligibility; no payment or fulfilment is automatic."""
from __future__ import annotations
from uuid import uuid4
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from feature_access import paid_until_utc, utc_now

PUBLIC_PRICE_MXN=250
SUBSCRIBER_PRICE_MXN=125
USES={'menu','whatsapp','redes','resenas','ubicacion','lealtad','otro'}
TRANSITIONS={'requested':{'confirmed','cancelled'},'confirmed':{'delivered','cancelled'},'delivered':set(),'cancelled':set()}

class CardRequest(BaseModel):
    quantity:int=Field(ge=1,le=20,strict=True)
    purpose:str
    note:str=Field(default='',max_length=500)
    request_key:str=Field(min_length=16,max_length=80)

class ChangeStatus(BaseModel):
    status:str

def eligible(c,bid):
    row=c.execute("""SELECT b.active AS business_active,l.status,l.paid_until,l.is_trial,l.plan
        FROM businesses b LEFT JOIN commercial_licenses l ON l.business_id=b.id
        WHERE b.id=?""",(bid,)).fetchone()
    if not row:return False
    expires=paid_until_utc(row['paid_until'])
    # Only paid, unexpired KiosTap subscriptions. Trial, grace, FlowPass-only,
    # legacy unverified access and revoked/suspended businesses do not qualify.
    return bool(row['business_active'] and row['status']=='active' and not row['is_trial']
        and row['plan'] in ('kiostap_esencial','kiostap_pro','combo_pro_negocio')
        and expires and expires>utc_now())

def attach_nfc_requests(app,connection,require_business,platform_auth,audit,now):
    with connection() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS nfc_requests (
            id TEXT PRIMARY KEY,business_id TEXT NOT NULL,request_key TEXT NOT NULL,
            requested_by TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 20),
            purpose TEXT NOT NULL,note TEXT NOT NULL,unit_price_mxn INTEGER NOT NULL,
            total_mxn INTEGER NOT NULL,status TEXT NOT NULL CHECK(status IN ('requested','confirmed','delivered','cancelled')),
            created_at TEXT NOT NULL,updated_at TEXT NOT NULL,
            UNIQUE(business_id,request_key),
            FOREIGN KEY(business_id) REFERENCES businesses(id)
        );
        CREATE INDEX IF NOT EXISTS nfc_requests_business_idx ON nfc_requests(business_id,created_at);
        """)
    @app.get('/api/businesses/{bid}/nfc-requests')
    def my_requests(bid:str,request:Request):
        require_business(request,bid,('owner',))
        with connection() as c:
            ok=eligible(c,bid)
            rows=c.execute("""SELECT id,quantity,purpose,note,unit_price_mxn,total_mxn,status,created_at
                FROM nfc_requests WHERE business_id=? ORDER BY created_at DESC LIMIT 100""",(bid,)).fetchall()
        return {'eligible':ok,'public_price_mxn':PUBLIC_PRICE_MXN,
                'subscriber_price_mxn':SUBSCRIBER_PRICE_MXN,'requests':[dict(r) for r in rows]}
    @app.post('/api/businesses/{bid}/nfc-requests',status_code=201)
    def create_request(bid:str,body:CardRequest,request:Request):
        user,_=require_business(request,bid,('owner',))
        if body.purpose not in USES:raise HTTPException(422,'Elige el uso de la tarjeta')
        with connection() as c:
            c.execute('BEGIN IMMEDIATE')
            previous=c.execute('SELECT * FROM nfc_requests WHERE business_id=? AND request_key=?',(bid,body.request_key)).fetchone()
            if previous:
                if (previous['quantity'],previous['purpose'],previous['note'])!=(body.quantity,body.purpose,body.note.strip()):
                    raise HTTPException(409,'La solicitud anterior tiene otros datos')
                return {'id':previous['id'],'status':previous['status'],'total_mxn':previous['total_mxn'],'duplicate':True}
            if not eligible(c,bid):raise HTTPException(403,'El descuento requiere una suscripción KiosTap pagada y vigente')
            if c.execute("SELECT COUNT(*) FROM nfc_requests WHERE business_id=? AND status='requested'",(bid,)).fetchone()[0]>=5:
                raise HTTPException(409,'Hay solicitudes pendientes; consulta su estado antes de crear otra')
            uid=str(uuid4());price=SUBSCRIBER_PRICE_MXN;total=price*body.quantity;ts=now()
            c.execute("INSERT INTO nfc_requests VALUES(?,?,?,?,?,?,?,?,?,'requested',?,?)",
                (uid,bid,body.request_key,user['id'],body.quantity,body.purpose,body.note.strip(),price,total,ts,ts))
            audit(c,bid,user['id'],'nfc_requested',{'request_id':uid,'quantity':body.quantity,'total_mxn':total})
        return {'id':uid,'status':'requested','total_mxn':total,'duplicate':False}
    @app.get('/api/platform/nfc-requests')
    def admin_requests(request:Request):
        platform_auth(request)
        with connection() as c:
            rows=c.execute("""SELECT n.id,n.business_id,b.name AS business_name,n.quantity,n.purpose,n.note,
                n.unit_price_mxn,n.total_mxn,n.status,n.created_at
                FROM nfc_requests n JOIN businesses b ON b.id=n.business_id
                ORDER BY CASE n.status WHEN 'requested' THEN 0 WHEN 'confirmed' THEN 1 ELSE 2 END,n.created_at DESC LIMIT 200""").fetchall()
        return {'requests':[dict(r) for r in rows]}
    @app.put('/api/platform/nfc-requests/{rid}/status')
    def admin_status(rid:str,body:ChangeStatus,request:Request):
        user=platform_auth(request)
        with connection() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM nfc_requests WHERE id=?',(rid,)).fetchone()
            if not row:raise HTTPException(404,'Solicitud no encontrada')
            if body.status==row['status']:return {'status':row['status']}
            if body.status not in TRANSITIONS[row['status']]:raise HTTPException(409,'Transición no permitida')
            c.execute('UPDATE nfc_requests SET status=?,updated_at=? WHERE id=?',(body.status,now(),rid))
            audit(c,row['business_id'],user['id'],'nfc_status_changed',{'request_id':rid,'status':body.status})
        return {'status':body.status}
