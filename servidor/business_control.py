"""KiosTap Business Control v0.32 — platform-only commercial bookkeeping.

Verified manual payment records are distinct from subscriptions, code issuance,
KiosTap restaurant sales, and FlowPass till receipts. No payment processing.
"""
from __future__ import annotations
from datetime import date, datetime, timezone, timedelta
from uuid import uuid4
from fastapi import Request, HTTPException
from pydantic import BaseModel, Field
from typing import Literal

METHODS = Literal['transferencia', 'efectivo', 'tarjeta_externa', 'otro']

class PaymentIn(BaseModel):
    amount_cents: int = Field(ge=1, le=1_000_000_000)
    paid_on: str = Field(min_length=10, max_length=10)
    method: METHODS
    reference: str = Field(min_length=4, max_length=100)
    note: str = Field(default='', max_length=500)

class ReversalIn(BaseModel):
    reason: str = Field(min_length=10, max_length=350)

class NoteIn(BaseModel):
    content: str = Field(min_length=4, max_length=800)


def attach_business_control(app, connection, platform_auth, audit, now):
    with connection() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS platform_payments (
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL,
            amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
            paid_on TEXT NOT NULL, method TEXT NOT NULL,
            reference TEXT NOT NULL, reference_key TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '', verified_by TEXT NOT NULL,
            recorded_at TEXT NOT NULL, reversed_at TEXT,
            reversed_by TEXT, reversal_reason TEXT,
            FOREIGN KEY(business_id) REFERENCES businesses(id),
            UNIQUE(business_id, reference_key)
        );
        CREATE INDEX IF NOT EXISTS ix_platform_payments_date ON platform_payments(paid_on, business_id);
        CREATE TABLE IF NOT EXISTS platform_account_notes (
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL,
            content TEXT NOT NULL, actor_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(business_id) REFERENCES businesses(id)
        );
        CREATE TABLE IF NOT EXISTS platform_alert_ack (
            user_id TEXT NOT NULL, alert_key TEXT NOT NULL,
            acknowledged_at TEXT NOT NULL,
            PRIMARY KEY(user_id, alert_key)
        );
        ''')

    def guard(req):
        return platform_auth(req)

    def ensure_business(c, bid):
        b=c.execute('SELECT id,name,slug,active,created_at FROM businesses WHERE id=?',(bid,)).fetchone()
        if not b:raise HTTPException(404,'Empresa no encontrada')
        return b

    def isodate(value):
        try:
            parsed=date.fromisoformat(value)
            if parsed.isoformat()!=value or parsed>datetime.now(timezone.utc).date():raise ValueError()
            return value
        except (ValueError,TypeError):
            raise HTTPException(422,'Fecha inválida o posterior a hoy (AAAA-MM-DD)')

    def payment_row(row):
        return {k:row[k] for k in ('id','business_id','amount_cents','paid_on','method','reference','note','recorded_at','reversed_at','reversal_reason')}

    def aggregate(c):
        month=datetime.now(timezone.utc).strftime('%Y-%m')
        totals=c.execute('''SELECT
            COALESCE(SUM(CASE WHEN reversed_at IS NULL THEN amount_cents ELSE 0 END),0) all_cents,
            COALESCE(SUM(CASE WHEN reversed_at IS NULL AND substr(paid_on,1,7)=? THEN amount_cents ELSE 0 END),0) month_cents,
            SUM(CASE WHEN reversed_at IS NULL THEN 1 ELSE 0 END) count
            FROM platform_payments''',(month,)).fetchone()
        series=c.execute('''SELECT substr(paid_on,1,7) month, SUM(amount_cents) amount_cents
               FROM platform_payments WHERE reversed_at IS NULL GROUP BY substr(paid_on,1,7)
               ORDER BY month DESC LIMIT 12''').fetchall()
        return {'received_month_cents':totals['month_cents'],'received_total_cents':totals['all_cents'],
                'payment_count':totals['count'] or 0, 'month':month,
                'months':[dict(r) for r in reversed(series)]}

    def alerts(c):
        businesses=c.execute('''SELECT b.id,b.name,b.active,l.status,l.paid_until
             FROM businesses b LEFT JOIN commercial_licenses l ON l.business_id=b.id''').fetchall()
        today=datetime.now(timezone.utc)
        out=[]
        for b in businesses:
            if not b['active']: continue
            if not b['status']:
                out.append({'key':'unlicensed:'+b['id'],'kind':'unlicensed','business_id':b['id'],'business_name':b['name'],
                    'title':'Sin licencia comercial','detail':'Revisar si necesita una licencia. No implica una deuda.'})
                continue
            if b['status']=='revoked':continue
            try:expiry=datetime.fromisoformat(b['paid_until']) if b['paid_until'] else None
            except ValueError:expiry=None
            if expiry and expiry.tzinfo is None:expiry=expiry.replace(tzinfo=timezone.utc)
            if not expiry or expiry<=today:
                out.append({'key':f'expired:{b["id"]}:{b["paid_until"]}', 'kind':'expired','business_id':b['id'],
                    'business_name':b['name'],'title':'Licencia vencida', 'detail':f'Venció: {b["paid_until"] or "sin fecha"}. Confirmar renovación.'})
            elif expiry<=today+timedelta(days=7):
                remaining=expiry-today
                milestone=1 if remaining<=timedelta(days=1) else 3 if remaining<=timedelta(days=3) else 7
                out.append({'key':f'expiring:{b["id"]}:{b["paid_until"]}:{milestone}', 'kind':'expiring','business_id':b['id'],
                    'business_name':b['name'],'title':f'Renovación: quedan hasta {milestone} días',
                    'detail':f'Vence el {expiry.date().isoformat()}. Contacta al titular si aún no renovó.'})
        pending=c.execute('''SELECT code.id,code.business_id,b.name,code.issued_at
          FROM commercial_codes code JOIN businesses b ON b.id=code.business_id
          WHERE code.redeemed_at IS NULL AND code.revoked_at IS NULL AND b.active=1''').fetchall()
        for r in pending:
            try: issued=datetime.fromisoformat(r['issued_at'])
            except ValueError:continue
            if issued.tzinfo is None:issued=issued.replace(tzinfo=timezone.utc)
            if issued<today-timedelta(days=7):
                out.append({'key':'unused:'+r['id'],'kind':'unused','business_id':r['business_id'],
                    'business_name':r['name'],'title':'Código sin utilizar',
                    'detail':'Emitido hace más de 7 días. Revisar entrega o anulación.'})
        severity={'expired':0,'expiring':1,'unused':2,'unlicensed':3}
        return sorted(out,key=lambda a:(severity.get(a['kind'],9),a['business_name']))

    @app.get('/api/platform/control/summary')
    def summary(req:Request):
        guard(req)
        with connection() as c:
            m=aggregate(c)
            all_alerts=alerts(c)
            count=c.execute('SELECT COUNT(*) FROM businesses').fetchone()[0]
            license_count=c.execute('SELECT COUNT(*) FROM commercial_licenses WHERE status=\'active\'').fetchone()[0]
        with connection() as c:
            reviewed={r['alert_key'] for r in c.execute('SELECT alert_key FROM platform_alert_ack WHERE user_id=?',(guard(req)['id'],)).fetchall()}
        return {**m,'business_count':count,'license_record_count':license_count,
                'unreviewed_alert_count':sum(a['key'] not in reviewed for a in all_alerts),
                'note':'Ingresos registrados manualmente, no conciliación bancaria ni facturación automática.'}

    @app.get('/api/platform/control/payments')
    def get_payments(req:Request,business_id:str|None=None):
        guard(req)
        with connection() as c:
            if business_id:ensure_business(c,business_id)
            rows=c.execute('''SELECT * FROM platform_payments WHERE (? IS NULL OR business_id=?)
                   ORDER BY paid_on DESC,recorded_at DESC LIMIT 400''',(business_id,business_id)).fetchall()
        return {'payments':[payment_row(r) for r in rows]}

    @app.post('/api/platform/control/businesses/{bid}/payments',status_code=201)
    def record_payment(bid:str,body:PaymentIn,req:Request):
        actor=guard(req); paid_on=isodate(body.paid_on)
        ref=body.reference.strip()
        if len(ref)<4:raise HTTPException(422,'La referencia necesita 4 caracteres o más')
        ref_key=ref.casefold()
        with connection() as c:
            ensure_business(c,bid)
            if c.execute('SELECT id FROM platform_payments WHERE business_id=? AND reference_key=?',(bid,ref_key)).fetchone():
                raise HTTPException(409,'Ya existe un cobro con esta referencia para esta empresa')
            pid=str(uuid4());ts=now()
            c.execute('''INSERT INTO platform_payments(id,business_id,amount_cents,paid_on,method,reference,reference_key,note,verified_by,recorded_at)
             VALUES(?,?,?,?,?,?,?,?,?,?)''',(pid,bid,body.amount_cents,paid_on,body.method,ref,ref_key,body.note.strip(),actor['id'],ts))
            audit(c,bid,actor['id'],'platform_payment_recorded',{'payment_id':pid,'amount_cents':body.amount_cents,'reference':ref})
        return {'id':pid,'business_id':bid,'amount_cents':body.amount_cents,'paid_on':paid_on,'status':'recorded'}

    @app.post('/api/platform/control/payments/{pid}/reverse')
    def reverse_payment(pid:str,body:ReversalIn,req:Request):
        actor=guard(req)
        with connection() as c:
            r=c.execute('SELECT id,business_id,reversed_at FROM platform_payments WHERE id=?',(pid,)).fetchone()
            if not r:raise HTTPException(404,'Cobro no encontrado')
            if r['reversed_at']:raise HTTPException(409,'El registro ya fue corregido')
            ts=now()
            c.execute('UPDATE platform_payments SET reversed_at=?,reversed_by=?,reversal_reason=? WHERE id=?',
                      (ts,actor['id'],body.reason.strip(),pid))
            audit(c,r['business_id'],actor['id'],'platform_payment_reversed',{'payment_id':pid,'reason':body.reason.strip()})
        return {'id':pid,'status':'reversed'}

    @app.get('/api/platform/control/businesses/{bid}/dossier')
    def dossier(bid:str,req:Request):
        guard(req)
        with connection() as c:
            b=ensure_business(c,bid)
            owner=c.execute('''SELECT u.display_name,u.email FROM memberships m
              JOIN users u ON u.id=m.user_id WHERE m.business_id=? AND m.role='owner' LIMIT 1''',(bid,)).fetchone()
            lic=c.execute('''SELECT plan,status,paid_until,extra_employees,base_price_snapshot,included_snapshot,extra_price_snapshot
               FROM commercial_licenses WHERE business_id=?''',(bid,)).fetchone()
            codes=c.execute('''SELECT id,plan,days,issued_at,redeemed_at,revoked_at,reference FROM commercial_codes
                    WHERE business_id=? ORDER BY issued_at DESC LIMIT 100''',(bid,)).fetchall()
            payments=c.execute('SELECT * FROM platform_payments WHERE business_id=? ORDER BY paid_on DESC LIMIT 200',(bid,)).fetchall()
            notes=c.execute('''SELECT id,content,created_at FROM platform_account_notes WHERE business_id=?
                      ORDER BY created_at DESC LIMIT 80''',(bid,)).fetchall()
            history=c.execute('''SELECT action,created_at FROM audit WHERE business_id=?
                  AND (action LIKE 'plan_%' OR action LIKE 'commercial_%' OR action LIKE 'platform_%')
                  ORDER BY id DESC LIMIT 60''',(bid,)).fetchall()
        return {'business':dict(b),'owner':dict(owner) if owner else None,'license':dict(lic) if lic else None,
                'codes':[{'id':r['id'],'plan':r['plan'],'days':r['days'],'issued_at':r['issued_at'],
                    'status':'used' if r['redeemed_at'] else 'revoked' if r['revoked_at'] else 'pending',
                    'reference':r['reference']} for r in codes],
                'payments':[payment_row(r) for r in payments],'notes':[dict(n) for n in notes],
                'audit':[dict(h) for h in history]}

    @app.post('/api/platform/control/businesses/{bid}/notes',status_code=201)
    def write_note(bid:str,body:NoteIn,req:Request):
        actor=guard(req)
        with connection() as c:
            ensure_business(c,bid)
            nid=str(uuid4())
            c.execute('INSERT INTO platform_account_notes VALUES(?,?,?,?,?)',(nid,bid,body.content.strip(),actor['id'],now()))
            audit(c,bid,actor['id'],'platform_company_note',{'note_id':nid})
        return {'id':nid,'status':'created'}

    @app.get('/api/platform/control/alerts')
    def get_alerts(req:Request):
        actor=guard(req)
        with connection() as c:
            items=alerts(c)
            acks={r['alert_key'] for r in c.execute('SELECT alert_key FROM platform_alert_ack WHERE user_id=?',(actor['id'],)).fetchall()}
        return {'alerts':[{**a,'acknowledged':a['key'] in acks} for a in items]}

    @app.post('/api/platform/control/alerts/ack')
    def ack_alert(req:Request, body:dict):
        actor=guard(req)
        key=body.get('key') if isinstance(body,dict) else None
        if not isinstance(key,str) or len(key)>200 or not key:raise HTTPException(422,'Alerta inválida')
        with connection() as c:
            if key not in {a['key'] for a in alerts(c)}:raise HTTPException(404,'La alerta ya no está activa')
            c.execute('''INSERT INTO platform_alert_ack(user_id,alert_key,acknowledged_at) VALUES(?,?,?)
                ON CONFLICT(user_id,alert_key) DO UPDATE SET acknowledged_at=excluded.acknowledged_at''',(actor['id'],key,now()))
        return {'acknowledged':True}
