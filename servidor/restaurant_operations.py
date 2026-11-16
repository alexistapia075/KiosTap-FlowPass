"""Restaurant tables and atomic pending-order edits/splits on the existing ledger."""
from __future__ import annotations
import hashlib,hmac,json,sqlite3
from uuid import uuid4
from datetime import datetime
from fastapi import Request,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field

class TableData(BaseModel):
    name:str=Field(min_length=1,max_length=40)
    seats:int=Field(default=4,ge=1,le=50)
    active:bool=True
class PendingEdit(BaseModel):
    expected_revision:int=Field(ge=0)
    client_key:str=Field(min_length=12,max_length=80)
    lines:list[dict]=Field(min_length=1,max_length=30)
    table_id:str|None=Field(default=None,max_length=80)
    customer:str=Field(default='',max_length=70)
    reason:str=Field(min_length=4,max_length=200)
class SplitBill(BaseModel):
    expected_revision:int=Field(ge=0)
    client_key:str=Field(min_length=12,max_length=80)
    # Each group specifies quantities for every original order line.
    groups:list[list[int]]=Field(min_length=2,max_length=12)

def schema(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS restaurant_tables(
      id TEXT PRIMARY KEY,business_id TEXT NOT NULL,name TEXT NOT NULL,seats INTEGER NOT NULL,
      active INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,
      UNIQUE(business_id,name),FOREIGN KEY(business_id) REFERENCES businesses(id));
    CREATE TABLE IF NOT EXISTS restaurant_operations(
      business_id TEXT NOT NULL,client_key TEXT NOT NULL,request_hash TEXT NOT NULL,response TEXT NOT NULL,
      created_at TEXT NOT NULL,PRIMARY KEY(business_id,client_key));
    CREATE INDEX IF NOT EXISTS ix_restaurant_tables_business ON restaurant_tables(business_id,active);
    ''')
    columns={r['name'] for r in con.execute('PRAGMA table_info(orders)')}
    for name,typ in [('table_id','TEXT'),('table_name','TEXT'),('revision','INTEGER NOT NULL DEFAULT 0'),('parent_order_id','TEXT'),('split_at','TEXT')]:
        if name not in columns:con.execute(f'ALTER TABLE orders ADD COLUMN {name} {typ}')
    con.execute('CREATE INDEX IF NOT EXISTS ix_orders_table_active ON orders(business_id,table_id,status)')
    con.execute('CREATE INDEX IF NOT EXISTS ix_orders_parent ON orders(business_id,parent_order_id)')

def resolve_table(con,bid,table_id,mode='here'):
    if not table_id:return None
    if mode!='here':raise HTTPException(422,'Una mesa solo puede usarse para comer aquí')
    table=con.execute('SELECT * FROM restaurant_tables WHERE business_id=? AND id=? AND active=1',(bid,table_id)).fetchone()
    if not table:raise HTTPException(422,'Mesa no disponible en este negocio')
    return table

def attach_restaurant(app,connection,require_business,public_business,audit,now,order_json,snapshot_lines,OrderLine,send_live,secret,tz,web):
    def denied(code,message):raise HTTPException(code,message)
    def request_hash(kind,oid,data):
        value=json.dumps([kind,oid,data.model_dump()],sort_keys=True,ensure_ascii=False,separators=(',',':'))
        return hmac.new(secret,value.encode(),hashlib.sha256).hexdigest()
    def previous(con,bid,key,fp):
        old=con.execute('SELECT * FROM restaurant_operations WHERE business_id=? AND client_key=?',(bid,key)).fetchone()
        if old:
            if not hmac.compare_digest(old['request_hash'],fp):denied(409,'Esta clave ya corresponde a otra operación')
            return json.loads(old['response'])
    def record(con,bid,key,fp,response):
        con.execute('INSERT INTO restaurant_operations VALUES(?,?,?,?,?)',(bid,key,fp,json.dumps(response),now()))
    def pending(con,bid,oid,revision):
        row=con.execute('SELECT * FROM orders WHERE business_id=? AND id=?',(bid,oid)).fetchone()
        if not row:denied(404,'Pedido no encontrado')
        if row['status']!='pending' or row['split_at'] or row['refunded_at'] or row['kitchen_stage'] or row['settled_cents']:denied(409,'Solo se puede modificar un pedido pendiente sin cobrar')
        if row['revision']!=revision:denied(409,'El pedido cambió en otra pantalla. Actualiza antes de continuar')
        return row

    @app.get('/mesas')
    def page():return FileResponse(web/'mesas.html',headers={'Cache-Control':'no-store'})

    @app.get('/api/businesses/{bid}/tables')
    def tables(bid:str,request:Request):
        require_business(request,bid)
        with connection() as con:
            rows=con.execute('''SELECT t.*,count(o.id) open_orders,coalesce(sum(CASE WHEN o.status='pending' THEN o.total_cents-o.settled_cents ELSE 0 END),0) pending_cents
            FROM restaurant_tables t LEFT JOIN orders o ON o.table_id=t.id AND o.business_id=t.business_id
              AND o.status IN ('pending','paid','ready') AND o.refunded_at IS NULL
            WHERE t.business_id=? GROUP BY t.id ORDER BY t.name''',(bid,)).fetchall()
        return {'tables':[dict(r) for r in rows]}

    @app.post('/api/businesses/{bid}/tables',status_code=201)
    def create_table(bid:str,data:TableData,request:Request):
        actor,_=require_business(request,bid,('owner',))
        name=data.name.strip()
        if not name:denied(422,'Escribe el nombre de la mesa')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            if con.execute('SELECT count(*) FROM restaurant_tables WHERE business_id=?',(bid,)).fetchone()[0]>=300:denied(409,'Máximo 300 mesas por negocio')
            key=str(uuid4())
            try:con.execute('INSERT INTO restaurant_tables VALUES(?,?,?,?,?,?)',(key,bid,name,data.seats,int(data.active),now()))
            except sqlite3.IntegrityError:denied(409,'Ya existe una mesa con ese nombre')
            audit(con,bid,actor['id'],'table_created',{'table_id':key,'name':name})
        return {'id':key}

    @app.put('/api/businesses/{bid}/tables/{table_id}')
    def update_table(bid:str,table_id:str,data:TableData,request:Request):
        actor,_=require_business(request,bid,('owner',))
        name=data.name.strip()
        if not name:denied(422,'Escribe el nombre de la mesa')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            if not con.execute('SELECT 1 FROM restaurant_tables WHERE business_id=? AND id=?',(bid,table_id)).fetchone():denied(404,'Mesa no encontrada')
            if not data.active and con.execute("SELECT 1 FROM orders WHERE business_id=? AND table_id=? AND status IN ('pending','paid','ready') AND refunded_at IS NULL",(bid,table_id)).fetchone():denied(409,'Finaliza los pedidos abiertos antes de desactivar la mesa')
            try:con.execute('UPDATE restaurant_tables SET name=?,seats=?,active=? WHERE business_id=? AND id=?',(name,data.seats,int(data.active),bid,table_id))
            except sqlite3.IntegrityError:denied(409,'Ya existe una mesa con ese nombre')
            audit(con,bid,actor['id'],'table_updated',{'table_id':table_id,'name':name,'active':data.active})
        return {'ok':True}

    @app.get('/api/public/{slug}/tables/{table_id}')
    def public_table(slug:str,table_id:str):
        b=public_business(slug)
        with connection() as con:t=resolve_table(con,b['id'],table_id)
        return {'id':t['id'],'name':t['name']}

    @app.put('/api/businesses/{bid}/orders/{oid}/pending')
    async def edit_order(bid:str,oid:str,data:PendingEdit,request:Request):
        actor,_=require_business(request,bid,('owner',))
        from pydantic import ValidationError
        try:lines=[OrderLine.model_validate(x) for x in data.lines]
        except ValidationError:denied(422,'Artículos inválidos')
        if len(data.reason.strip())<4:denied(422,'Indica el motivo del cambio')
        fp=request_hash('edit',oid,data)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            replay=previous(con,bid,data.client_key,fp)
            if replay:return replay
            order=pending(con,bid,oid,data.expected_revision)
            table=resolve_table(con,bid,data.table_id,order['mode'])
            items,total=snapshot_lines(con,bid,lines)
            con.execute('UPDATE orders SET items=?,total_cents=?,customer=?,table_id=?,table_name=?,revision=revision+1,updated_at=? WHERE business_id=? AND id=?',
                        (json.dumps(items,ensure_ascii=False),total,data.customer.strip(),table['id'] if table else None,table['name'] if table else None,now(),bid,oid))
            audit(con,bid,actor['id'],'pending_order_edited',{'before_items':json.loads(order['items']),'after_items':items,'before_cents':order['total_cents'],'after_cents':total,'reason':data.reason.strip(),'revision':order['revision']+1},oid)
            response={'order':order_json(con.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone())}
            record(con,bid,data.client_key,fp,response)
        await send_live(bid,'order_updated',{'id':oid})
        return response

    @app.post('/api/businesses/{bid}/orders/{oid}/split')
    async def split_order(bid:str,oid:str,data:SplitBill,request:Request):
        actor,_=require_business(request,bid,('owner',))
        fp=request_hash('split',oid,data)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            replay=previous(con,bid,data.client_key,fp)
            if replay:return replay
            order=pending(con,bid,oid,data.expected_revision)
            if order['parent_order_id']:denied(409,'Esta cuenta ya procede de una división; elige todas las cuentas al dividir el pedido original')
            items=json.loads(order['items']);groups=data.groups
            if any(len(g)!=len(items) or any(type(q)!=int or q<0 or q>99 for q in g) or not any(g) for g in groups):denied(422,'Cada cuenta debe contener cantidades válidas y al menos un artículo')
            if any(sum(g[i] for g in groups)!=item['quantity'] for i,item in enumerate(items)):denied(422,'Reparte exactamente todos los artículos entre las cuentas')
            ts=now();day=datetime.now(tz).strftime('%Y-%m-%d')
            folio=con.execute('SELECT coalesce(max(folio),0)+1 FROM orders WHERE business_id=? AND business_day=?',(bid,day)).fetchone()[0]
            children=[]
            for index,group in enumerate(groups):
                parts=[]
                for item,q in zip(items,group):
                    if q:
                        if item['subtotal_cents']%item['quantity']:denied(409,'El importe histórico no se puede dividir por unidades')
                        parts.append({**item,'quantity':q,'subtotal_cents':item['subtotal_cents']//item['quantity']*q})
                total=sum(p['subtotal_cents'] for p in parts);child=str(uuid4())
                con.execute('''INSERT INTO orders(id,business_id,folio,business_day,status,items,total_cents,mode,customer,public_order,created_at,updated_at,table_id,table_name,parent_order_id)
                     VALUES(?,?,?,?,'pending',?,?,?,?,0,?,?,?,?,?)''',
                     (child,bid,folio+index,day,json.dumps(parts,ensure_ascii=False),total,order['mode'],('Cuenta '+str(index+1)+' · '+order['customer'])[:70],ts,ts,order['table_id'],order['table_name'],oid))
                children.append(order_json(con.execute('SELECT * FROM orders WHERE id=?',(child,)).fetchone()))
            if sum(c['total_cents'] for c in children)!=order['total_cents']:denied(409,'El total dividido no coincide con el pedido')
            con.execute("UPDATE orders SET status='cancelled',split_at=?,updated_at=?,revision=revision+1 WHERE id=? AND business_id=?",(ts,ts,oid,bid))
            audit(con,bid,actor['id'],'order_split',{'children':[c['id'] for c in children],'total_cents':order['total_cents']},oid)
            response={'parent_id':oid,'orders':children}
            record(con,bid,data.client_key,fp,response)
        await send_live(bid,'order_updated',{'id':oid,'split':True})
        return response

