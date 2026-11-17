"""Restaurant service: independent preparation, recorded tenders and retry-safe refunds.
Card/transfer are records of externally confirmed payments, never gateway charges.
"""
import hashlib,hmac,json
from uuid import uuid4
from fastapi import Request,HTTPException
from pydantic import BaseModel,Field,StrictInt
from fastapi.responses import FileResponse


def schema(con):
    cols={r['name'] for r in con.execute('PRAGMA table_info(orders)')}
    for name,kind in [('kitchen_stage','TEXT'),('service_managed','INTEGER NOT NULL DEFAULT 0'),
                      ('settled_cents','INTEGER NOT NULL DEFAULT 0'),('refund_total_cents','INTEGER NOT NULL DEFAULT 0')]:
        if name not in cols:con.execute(f'ALTER TABLE orders ADD COLUMN {name} {kind}')
    con.executescript('''
    CREATE TABLE IF NOT EXISTS restaurant_staff_roles(
      business_id TEXT NOT NULL,user_id TEXT NOT NULL,role TEXT NOT NULL CHECK(role='waiter'),
      PRIMARY KEY(business_id,user_id),FOREIGN KEY(business_id,user_id) REFERENCES memberships(business_id,user_id));
    CREATE TABLE IF NOT EXISTS restaurant_payments(
      id TEXT PRIMARY KEY,business_id TEXT NOT NULL,order_id TEXT NOT NULL,shift_id TEXT NOT NULL,
      method TEXT NOT NULL CHECK(method IN ('cash','card','transfer')),
      amount_cents INTEGER NOT NULL CHECK(amount_cents>0),tip_cents INTEGER NOT NULL CHECK(tip_cents>=0),
      refunded_cents INTEGER NOT NULL DEFAULT 0,refunded_tip_cents INTEGER NOT NULL DEFAULT 0,
      received_cents INTEGER NOT NULL,created_at TEXT NOT NULL,
      FOREIGN KEY(order_id) REFERENCES orders(id));
    CREATE INDEX IF NOT EXISTS ix_restaurant_payments_order ON restaurant_payments(business_id,order_id);
    CREATE TABLE IF NOT EXISTS restaurant_refunds(
      id TEXT PRIMARY KEY,business_id TEXT NOT NULL,order_id TEXT NOT NULL,payment_id TEXT NOT NULL,shift_id TEXT NOT NULL,
      amount_cents INTEGER NOT NULL,tip_cents INTEGER NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL,
      FOREIGN KEY(payment_id) REFERENCES restaurant_payments(id));
    CREATE TABLE IF NOT EXISTS restaurant_service_requests(
      business_id TEXT NOT NULL,client_key TEXT NOT NULL,request_hash TEXT NOT NULL,response TEXT NOT NULL,
      PRIMARY KEY(business_id,client_key));
    ''')


# The legacy membership remains 'kitchen'; every operational authorization uses
# this effective role. Existing CHECK constraints and foreign keys stay intact.
ROLE_SQL="CASE WHEN m.role='kitchen' AND EXISTS(SELECT 1 FROM restaurant_staff_roles sr WHERE sr.business_id=m.business_id AND sr.user_id=m.user_id) THEN 'waiter' ELSE m.role END"

class Operation(BaseModel):
    client_key:str=Field(min_length=12,max_length=80)
    expected_revision:StrictInt=Field(ge=0)
class KitchenAction(Operation):
    stage:str=Field(pattern='^(preparing|ready|delivered)$')
class Cancel(Operation):
    reason:str=Field(min_length=8,max_length=200)
class Tender(BaseModel):
    method:str=Field(pattern='^(cash|card|transfer)$')
    amount_cents:StrictInt=Field(gt=0,le=100000000)
    tip_cents:StrictInt=Field(default=0,ge=0,le=100000000)
    received_cents:StrictInt|None=Field(default=None,ge=0,le=100000000)
class Payment(Operation):
    shift_id:str=Field(min_length=1,max_length=80)
    tenders:list[Tender]=Field(min_length=1,max_length=3)
class Refund(Operation):
    shift_id:str=Field(min_length=1,max_length=80)
    payment_id:str=Field(min_length=1,max_length=80)
    amount_cents:StrictInt=Field(ge=0,le=100000000)
    tip_cents:StrictInt=Field(default=0,ge=0,le=100000000)
    reason:str=Field(min_length=8,max_length=200)


def attach(s):
    app=s.app
    def fail(message,code=409):raise HTTPException(code,message)
    def authorize(req,bid,roles,section):
        actor,member=s.require_business(req,bid,roles)
        if member['role']!='owner':
            with s.connection() as con:visible=s.employee_sections(con,bid,actor['id'],member['role'])
            if section not in visible:fail('El dueño no ha autorizado esta operación',403)
        return actor
    def load(con,bid,oid,revision):
        o=con.execute('SELECT * FROM orders WHERE business_id=? AND id=?',(bid,oid)).fetchone()
        if not o:fail('Pedido no encontrado',404)
        if o['revision']!=revision:fail('El pedido cambió. Actualiza y revisa antes de continuar')
        if o['split_at'] or o['refunded_at'] or o['status']=='cancelled':fail('Este pedido ya no admite operaciones')
        return o
    def prior(con,bid,oid,actor,kind,data):
        raw=json.dumps([oid,actor,kind,data.model_dump()],sort_keys=True,separators=(',',':'))
        fp=hmac.new(s.TRACK_KEY,raw.encode(),hashlib.sha256).hexdigest()
        row=con.execute('SELECT * FROM restaurant_service_requests WHERE business_id=? AND client_key=?',(bid,data.client_key)).fetchone()
        if row:
            if not hmac.compare_digest(row['request_hash'],fp):fail('Esta clave corresponde a otra operación')
            return fp,json.loads(row['response'])
        return fp,None
    def record(con,bid,data,fp,result):
        con.execute('INSERT INTO restaurant_service_requests VALUES(?,?,?,?)',(bid,data.client_key,fp,json.dumps(result)))
    def stock(con,bid,o,actor,ts):
        if not con.execute('SELECT 1 FROM inventory_order_costs WHERE business_id=? AND order_id=?',(bid,o['id'])).fetchone():
            try:s.settle_inventory(con,bid,o['id'],json.loads(o['items']),actor,ts)
            except ValueError as exc:fail(str(exc))
    def shift(con,bid,shift_id):
        row=con.execute('SELECT * FROM shifts WHERE business_id=? AND id=? AND closed_at IS NULL',(bid,shift_id)).fetchone()
        if not row:fail('El turno cambió o está cerrado. Revisa la caja')
        return row
    def balance(con,sh):
        return sh['opening_cents']+con.execute("SELECT coalesce(sum(CASE WHEN kind IN ('in','sale') THEN amount_cents ELSE -amount_cents END),0) FROM cash_events WHERE shift_id=?",(sh['id'],)).fetchone()[0]
    def event(con,bid,actor,sh,kind,amount,note,oid,ts):
        if amount:con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',(str(uuid4()),sh['id'],bid,actor,kind,amount,note,ts,oid))

    @app.get('/servicio')
    def page():return FileResponse(s.WEB/'service_workflow.html',headers={'Cache-Control':'no-store'})

    @app.get('/service_workflow.js')
    def script():return FileResponse(s.WEB/'service_workflow.js',media_type='application/javascript',headers={'Cache-Control':'no-cache'})

    @app.post('/api/businesses/{bid}/orders/{oid}/service-cancel')
    async def cancel(bid:str,oid:str,data:Cancel,req:Request):
        actor=authorize(req,bid,('owner',),'orders')
        if len(data.reason.strip())<8:fail('Describe el motivo de cancelación',422)
        with s.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            fp,replay=prior(con,bid,oid,actor['id'],'cancel',data)
            if replay:return replay
            o=load(con,bid,oid,data.expected_revision)
            if not o['service_managed']:fail('Cancela este pedido desde Caja')
            if o['paid_at'] and not o['settled_cents'] and o['total_cents']>0:fail('Devuelve primero el cobro original')
            if con.execute('SELECT 1 FROM restaurant_payments WHERE business_id=? AND order_id=? AND (amount_cents>refunded_cents OR tip_cents>refunded_tip_cents)',(bid,oid)).fetchone():fail('Devuelve todos los abonos y propinas antes de cancelar')
            con.execute("UPDATE orders SET status='cancelled',updated_at=?,revision=revision+1 WHERE id=?",(s.now(),oid))
            s.audit(con,bid,actor['id'],'service_cancel',{'reason':data.reason.strip(),'inventory_restored':False},oid)
            result={'ok':True};record(con,bid,data,fp,result)
        await s.send_live(bid,'status_changed',{'id':oid,'status':'cancelled'})
        return result

    @app.get('/api/businesses/{bid}/orders/{oid}/payments')
    def payments(bid:str,oid:str,req:Request):
        authorize(req,bid,('owner','cashier'),'cashier')
        with s.connection() as con:
            if not con.execute('SELECT 1 FROM orders WHERE business_id=? AND id=?',(bid,oid)).fetchone():fail('Pedido no encontrado',404)
            rows=con.execute('SELECT * FROM restaurant_payments WHERE business_id=? AND order_id=? ORDER BY created_at,id',(bid,oid)).fetchall()
        return {'payments':[dict(r) for r in rows]}

    @app.post('/api/businesses/{bid}/orders/{oid}/kitchen')
    async def kitchen(bid:str,oid:str,data:KitchenAction,req:Request):
        section='orders' if data.stage in ('preparing','delivered') else 'kitchen'
        if data.stage=='delivered':
            _,member=s.require_business(req,bid)
            if member['role']=='kitchen':section='kitchen'
        roles=('owner','waiter') if data.stage=='preparing' else ('owner','kitchen','waiter') if data.stage=='delivered' else ('owner','kitchen')
        actor=authorize(req,bid,roles,section)
        with s.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            fp,replay=prior(con,bid,oid,actor['id'],'kitchen',data)
            if replay:return replay
            o=load(con,bid,oid,data.expected_revision)
            if data.stage=='preparing' and o['public_order'] and o['qr_mode']=='pay_first' and not o['paid_at']:
                fail('Este pedido QR requiere pago antes de enviarse a cocina')
            current=o['kitchen_stage'] or {'paid':'preparing','ready':'ready','delivered':'delivered'}.get(o['status'])
            if data.stage!={None:'preparing','preparing':'ready','ready':'delivered'}.get(current):fail('Transición de cocina no válida')
            ts=s.now()
            if data.stage=='preparing':stock(con,bid,o,actor['id'],ts)
            status=o['status']
            if o['total_cents']==0 and not o['paid_at']:
                con.execute('UPDATE orders SET paid_at=? WHERE id=?',(ts,oid))
            if o['paid_at'] or o['total_cents']==0:status={'preparing':'paid','ready':'ready','delivered':'delivered'}[data.stage]
            con.execute('UPDATE orders SET kitchen_stage=?,service_managed=1,status=?,revision=revision+1,updated_at=? WHERE id=?',
                        (data.stage,status,ts,oid))
            if data.stage in ('ready','delivered'):
                column='ready_at' if data.stage=='ready' else 'delivered_at'
                con.execute(f'UPDATE orders SET {column}=? WHERE id=?',(ts,oid))
            s.audit(con,bid,actor['id'],'kitchen_stage',{'from':current,'to':data.stage},oid)
            result={'ok':True,'stage':data.stage};record(con,bid,data,fp,result)
        await s.send_live(bid,'status_changed',{'id':oid,'kitchen_stage':data.stage})
        return result

    @app.post('/api/businesses/{bid}/orders/{oid}/payments')
    async def pay(bid:str,oid:str,data:Payment,req:Request):
        actor=authorize(req,bid,('owner','cashier'),'cashier')
        with s.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            fp,replay=prior(con,bid,oid,actor['id'],'payment',data)
            if replay:return replay
            o=load(con,bid,oid,data.expected_revision)
            if o['paid_at']:fail('El pedido ya está liquidado')
            sh=shift(con,bid,data.shift_id)
            amount=sum(t.amount_cents for t in data.tenders)
            if len({t.method for t in data.tenders})!=len(data.tenders):fail('Combina los importes del mismo método',422)
            if amount>o['total_cents']-o['settled_cents']:fail('El abono supera el saldo pendiente')
            tips=sum(t.tip_cents for t in data.tenders)
            if tips>amount*2:fail('Revisa la propina: supera el 200% del abono',422)
            ts=s.now();change=0;ids=[]
            # Reserve/consume ingredients once at preparation or first financial commitment.
            stock(con,bid,o,actor['id'],ts)
            for t in data.tenders:
                required=t.amount_cents+t.tip_cents
                received=t.received_cents if t.method=='cash' else required
                if received is None or received<required:fail('El efectivo debe cubrir el abono y la propina',422)
                if t.method=='cash':change+=received-required
                pid=str(uuid4());ids.append(pid)
                con.execute('''INSERT INTO restaurant_payments(id,business_id,order_id,shift_id,method,amount_cents,tip_cents,received_cents,created_at)
                  VALUES(?,?,?,?,?,?,?,?,?)''',(pid,bid,oid,sh['id'],t.method,t.amount_cents,t.tip_cents,received,ts))
                if t.method=='cash':
                    event(con,bid,actor['id'],sh,'sale',t.amount_cents,json.dumps({'payment_id':pid,'received':received,'change':received-required}),oid,ts)
                    event(con,bid,actor['id'],sh,'in',t.tip_cents,json.dumps({'payment_id':pid,'kind':'tip'}),oid,ts)
            total_paid=o['settled_cents']+amount
            full=total_paid==o['total_cents']
            stage=o['kitchen_stage'] or ('preparing' if full else None)
            status=({'preparing':'paid','ready':'ready','delivered':'delivered'}[stage] if full else 'pending')
            con.execute('''UPDATE orders SET settled_cents=?,service_managed=1,kitchen_stage=?,status=?,paid_at=?,updated_at=?,revision=revision+1 WHERE id=?''',
                        (total_paid,stage,status,ts if full else None,ts,oid))
            s.audit(con,bid,actor['id'],'restaurant_payment',{'payments':ids,'amount_cents':amount,'tip_cents':tips},oid)
            result={'ok':True,'payment_ids':ids,'change_cents':change,'remaining_cents':o['total_cents']-total_paid}
            record(con,bid,data,fp,result)
        await s.send_live(bid,'status_changed',{'id':oid,'status':status})
        return result

    @app.post('/api/businesses/{bid}/orders/{oid}/payment-refunds')
    async def refund(bid:str,oid:str,data:Refund,req:Request):
        actor=authorize(req,bid,('owner',),'cashier')
        if len(data.reason.strip())<8 or data.amount_cents+data.tip_cents<=0:fail('Indica importe y motivo de devolución',422)
        with s.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            fp,replay=prior(con,bid,oid,actor['id'],'refund',data)
            if replay:return replay
            o=load(con,bid,oid,data.expected_revision);sh=shift(con,bid,data.shift_id)
            p=con.execute('SELECT * FROM restaurant_payments WHERE business_id=? AND order_id=? AND id=?',(bid,oid,data.payment_id)).fetchone()
            if not p:fail('Cobro no encontrado',404)
            if data.amount_cents>p['amount_cents']-p['refunded_cents'] or data.tip_cents>p['tip_cents']-p['refunded_tip_cents']:fail('La devolución supera el saldo de ese cobro')
            if p['method']=='cash' and data.amount_cents+data.tip_cents>balance(con,sh):fail('Efectivo insuficiente para devolver')
            ts=s.now();rid=str(uuid4())
            con.execute('UPDATE restaurant_payments SET refunded_cents=refunded_cents+?,refunded_tip_cents=refunded_tip_cents+? WHERE id=?',(data.amount_cents,data.tip_cents,p['id']))
            con.execute('INSERT INTO restaurant_refunds VALUES(?,?,?,?,?,?,?,?,?)',(rid,bid,oid,p['id'],sh['id'],data.amount_cents,data.tip_cents,data.reason.strip(),ts))
            if p['method']=='cash':
                event(con,bid,actor['id'],sh,'refund',data.amount_cents+data.tip_cents,data.reason.strip(),None,ts)
            refunded=o['refund_total_cents']+data.amount_cents
            # Partial refunds never turn a settled sale back into a debt.
            con.execute('UPDATE orders SET refund_total_cents=?,updated_at=?,revision=revision+1 WHERE id=?',(refunded,ts,oid))
            s.audit(con,bid,actor['id'],'restaurant_refund',{'payment_id':p['id'],'method':p['method'],'amount_cents':data.amount_cents,'tip_cents':data.tip_cents,'reason':data.reason.strip()},oid)
            result={'ok':True,'refund_id':rid,'method':p['method']};record(con,bid,data,fp,result)
        await s.send_live(bid,'order_updated',{'id':oid})
        return result

    @app.get('/api/businesses/{bid}/shift/tender-summary')
    def summary(bid:str,req:Request):
        authorize(req,bid,('owner','cashier'),'cashier')
        with s.connection() as con:
            sh=con.execute('SELECT * FROM shifts WHERE business_id=? ORDER BY opened_at DESC LIMIT 1',(bid,)).fetchone()
            if not sh:return {'methods':[],'shift_id':None}
            rows=con.execute('''SELECT method,sum(amount_cents) gross_cents,sum(tip_cents) tips_cents
              FROM restaurant_payments WHERE business_id=? AND shift_id=? GROUP BY method''',(bid,sh['id'])).fetchall()
            methods={r['method']:dict(r) for r in rows}
            refunds=con.execute('''SELECT p.method,sum(r.amount_cents) refund_cents,sum(r.tip_cents) tip_refund_cents FROM restaurant_refunds r JOIN restaurant_payments p ON p.id=r.payment_id WHERE r.business_id=? AND r.shift_id=? GROUP BY p.method''',(bid,sh['id'])).fetchall()
            for r in refunds:
                methods.setdefault(r['method'],{'method':r['method'],'gross_cents':0,'tips_cents':0}).update(dict(r))
            for r in methods.values():
                r.setdefault('refund_cents',0);r.setdefault('tip_refund_cents',0)
                r['net_cents']=r['gross_cents']-r['refund_cents']
        return {'shift_id':sh['id'],'methods':list(methods.values()),
                'note':'Cobros registrados en este turno; tarjeta y transferencia se confirman fuera de KiosTap. El saldo de efectivo se consulta en Caja.'}
