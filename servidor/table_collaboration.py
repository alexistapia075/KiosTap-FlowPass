"""KiosTap V61: collaborative QR table cart (online pilot, disabled by default).

One SQLite row per business/table, optimistic revisions, one frozen checkout.
The public QR is a bearer capability for the table: display this feature only
in supervised pilots; it is not a substitute for a rotating physical table code.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
import hashlib
import hmac
import json
import os
import secrets
import time
from uuid import uuid4

from fastapi import HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

FEATURE_FLAG = 'KIOSTAP_SHARED_TABLES'


def schema(con):
    con.execute("""
    CREATE TABLE IF NOT EXISTS table_shared_carts(
      business_id TEXT NOT NULL,
      table_id TEXT NOT NULL,
      session_id TEXT NOT NULL,
      revision INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL DEFAULT 'open'
        CHECK(status IN ('open','submitting','submitted')),
      lines_json TEXT NOT NULL DEFAULT '[]',
      frozen_order_json TEXT,
      order_id TEXT,
      tracking_token TEXT,
      folio INTEGER,
      updated_at TEXT NOT NULL,
      PRIMARY KEY(business_id,table_id),
      FOREIGN KEY(business_id) REFERENCES businesses(id),
      FOREIGN KEY(table_id) REFERENCES restaurant_tables(id)
    )
    """)
    con.execute("""
    CREATE TABLE IF NOT EXISTS table_shared_codes(
      business_id TEXT NOT NULL,
      table_id TEXT NOT NULL,
      secret_hash TEXT NOT NULL,
      changed_at TEXT NOT NULL,
      PRIMARY KEY(business_id,table_id),
      FOREIGN KEY(table_id) REFERENCES restaurant_tables(id)
    )
    """)


class Join(BaseModel):
    code: str = Field(min_length=10,max_length=20)


class Mutation(BaseModel):
    expected_revision: int = Field(ge=0)
    action: str = Field(pattern='^(add|remove)$')
    product_id: str = Field(default='', max_length=100)
    quantity: int = Field(default=1, ge=1, le=99)
    extra_ids: list[str] = Field(default_factory=list, max_length=8)
    note: str = Field(default='', max_length=200)
    guest: str = Field(default='', max_length=45)
    line_id: str = Field(default='', max_length=80)


class Submit(BaseModel):
    expected_revision: int = Field(ge=0)
    customer: str = Field(default='', max_length=70)
    payment_timing: str = Field(pattern='^(before|after)$')


class NewRound(BaseModel):
    expected_revision: int = Field(ge=0)


def attach(app, connection, public_business, resolve_table, snapshot_lines,
           OrderLine, OrderData, create_order, now, web, require_business, secret):
    def allowed():
        if os.getenv(FEATURE_FLAG, '0') != '1':
            raise HTTPException(404, 'Función no habilitada')

    def get_business_table(slug, table_id, con):
        allowed()
        business = public_business(slug)
        table = resolve_table(con, business['id'], table_id, 'here')
        return business, table

    def code_digest(bid, table, code):
        return hmac.new(secret, (bid+':'+table+':'+code).encode(),hashlib.sha256).hexdigest()

    def code_row(con,bid,table):
        return con.execute(
            'SELECT secret_hash FROM table_shared_codes WHERE business_id=? AND table_id=?',
            (bid,table)
        ).fetchone()

    def cookie_path(slug,table):
        from urllib.parse import quote
        return '/api/public/'+quote(slug,safe='')+'/tables/'+quote(table,safe='')+'/shared'

    def grant_token(bid,table,code_hash):
        # The signed cookie is bound to the current table-code hash and expires
        # automatically. Rotating the physical code revokes every old cookie.
        exp=str(int(time.time())+4*3600)
        nonce=secrets.token_hex(8)
        msg=':'.join([bid,table,code_hash,exp,nonce]).encode()
        sig=hmac.new(secret,msg,hashlib.sha256).hexdigest()
        return exp+'.'+nonce+'.'+sig

    def require_code(req,con,bid,table):
        row=code_row(con,bid,table)
        if not row: raise HTTPException(403,'El negocio todavía no habilitó el acceso compartido a esta mesa')
        token=req.cookies.get('kt_shared_access','')
        parts=token.split('.')
        if len(parts)!=3:raise HTTPException(403,'Introduce el código que aparece en la mesa')
        exp,nonce,sig=parts
        if not exp.isdecimal() or len(exp)>12 or len(nonce)!=16 or len(sig)!=64:
            raise HTTPException(403,'Acceso de mesa inválido')
        if int(exp)<int(time.time()) or int(exp)>int(time.time())+4*3600:
            raise HTTPException(403,'El código de acceso caducó')
        msg=':'.join([bid,table,row['secret_hash'],exp,nonce]).encode()
        expected=hmac.new(secret,msg,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,sig):
            raise HTTPException(403,'Acceso revocado. Solicita el código actualizado')

    peers=defaultdict(set)

    async def broadcast(bid,table,event='cart_changed'):
        connections=list(peers.get((bid,table),set()))
        for ws in connections:
            try:
                await ws.send_json({'type':event,'table_id':table})
                if event=='access_revoked':
                    await ws.close(code=1008)
            except Exception:
                pass
            if event=='access_revoked' or ws.client_state.name=='DISCONNECTED':
                peers[(bid,table)].discard(ws)

    def initial(con, business_id, table_id):
        row = con.execute(
            'SELECT * FROM table_shared_carts WHERE business_id=? AND table_id=?',
            (business_id, table_id)
        ).fetchone()
        if row:
            return row
        con.execute(
            """INSERT INTO table_shared_carts
            (business_id,table_id,session_id,lines_json,updated_at)
            VALUES (?,?,?,'[]',?)""",
            (business_id,table_id,str(uuid4()),now())
        )
        return con.execute(
            'SELECT * FROM table_shared_carts WHERE business_id=? AND table_id=?',
            (business_id,table_id)
        ).fetchone()

    def view(row, table):
        lines = json.loads(row['lines_json'])
        return {
            'table': {'id':table['id'], 'name':table['name']},
            'session_id': row['session_id'],
            'revision':row['revision'], 'status':row['status'],
            'lines':lines,
            'total_cents':sum(x['subtotal_cents'] for x in lines),
            'order': ({
                'id':row['order_id'], 'folio':row['folio'],
                'tracking_token':row['tracking_token']
            } if row['order_id'] else None)
        }

    def same_origin(request):
        origin = request.headers.get('origin')
        if origin:
            from urllib.parse import urlsplit
            u = urlsplit(origin)
            if u.scheme != request.url.scheme or u.netloc.lower() != request.url.netloc.lower():
                raise HTTPException(403,'Origen no permitido')

    @app.get('/pedido-compartido/{slug}')
    def shared_page(slug:str):
        allowed()
        public_business(slug)
        return FileResponse(web/'pedido_compartido.html',
                            headers={'Cache-Control':'no-store'})

    @app.post('/api/businesses/{bid}/tables/{table_id}/shared-code/rotate')
    async def rotate_code(bid:str,table_id:str,request:Request):
        allowed()
        same_origin(request)
        actor,_=require_business(request,bid,('owner',))
        alphabet='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
        code=''.join(secrets.choice(alphabet) for _ in range(12))
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            table=resolve_table(con,bid,table_id,'here')
            current=con.execute(
                'SELECT status FROM table_shared_carts WHERE business_id=? AND table_id=?',
                (bid,table_id)
            ).fetchone()
            if current and current['status']=='submitting':
                raise HTTPException(409,'Hay un envío pendiente de confirmación. Resuélvelo antes de cambiar el código')
            new_hash=code_digest(bid,table_id,code)
            con.execute('''INSERT INTO table_shared_codes(business_id,table_id,secret_hash,changed_at)
                VALUES(?,?,?,?) ON CONFLICT(business_id,table_id)
                DO UPDATE SET secret_hash=excluded.secret_hash,changed_at=excluded.changed_at''',
                (bid,table_id,new_hash,now()))
            # The new guests must never see or reuse the previous party's cart
            # or order tracking. Completed orders and payments remain untouched.
            if current:
                con.execute('''UPDATE table_shared_carts
                    SET session_id=?,revision=revision+1,status='open',
                    lines_json='[]',frozen_order_json=NULL,order_id=NULL,
                    tracking_token=NULL,folio=NULL,updated_at=?
                    WHERE business_id=? AND table_id=?''',
                    (str(uuid4()),now(),bid,table_id))
        await broadcast(bid,table_id,'access_revoked')
        return {'table_id':table_id,'table_name':table['name'],'code':code,
                'note':'Muestra este código físicamente en la mesa. Al regenerarlo se invalidan los anteriores.'}

    @app.post('/api/public/{slug}/tables/{table_id}/shared/join')
    def join(slug:str,table_id:str,data:Join,request:Request):
        same_origin(request)
        with connection() as con:
            business,table=get_business_table(slug,table_id,con)
            row=code_row(con,business['id'],table_id)
            if not row or not hmac.compare_digest(row['secret_hash'],code_digest(business['id'],table_id,data.code.strip().upper())):
                raise HTTPException(403,'Código incorrecto o no disponible. Consulta al personal')
            token=grant_token(business['id'],table_id,row['secret_hash'])
        response=JSONResponse({'ok':True,'table':table['name']})
        response.set_cookie('kt_shared_access',token,httponly=True,
            secure=request.url.scheme=='https',samesite='strict',max_age=4*3600,
            path=cookie_path(slug,table_id))
        return response

    @app.websocket('/api/public/{slug}/tables/{table_id}/shared/live')
    async def shared_live(ws:WebSocket,slug:str,table_id:str):
        from urllib.parse import urlsplit
        origin=ws.headers.get('origin','')
        if origin:
            parsed=urlsplit(origin)
            expected='https' if ws.url.scheme=='wss' else 'http'
            if parsed.scheme!=expected or parsed.netloc.lower()!=ws.url.netloc.lower():
                await ws.close(code=1008)
                return
        elif os.getenv('MESA_PRODUCTION','0')=='1':
            await ws.close(code=1008)
            return
        try:
            with connection() as con:
                business,table=get_business_table(slug,table_id,con)
                require_code(ws,con,business['id'],table_id)
            bid=business['id']
        except HTTPException:
            await ws.close(code=1008)
            return
        await ws.accept()
        peers[(bid,table_id)].add(ws)
        try:
            await ws.send_json({'type':'connected','table_id':table_id})
            while True:
                try:
                    message=await asyncio.wait_for(ws.receive_text(),timeout=20)
                except asyncio.TimeoutError:
                    message=''
                with connection() as con:
                    require_code(ws,con,bid,table_id)
                if message=='ping':
                    await ws.send_json({'type':'pong'})
        except (WebSocketDisconnect,HTTPException,RuntimeError):
            pass
        finally:
            peers[(bid,table_id)].discard(ws)
            try:
                await ws.close(code=1008)
            except Exception:
                pass

    @app.get('/api/public/{slug}/tables/{table_id}/shared')
    def shared_read(slug:str, table_id:str,request:Request,response:Response):
        response.headers['Cache-Control']='no-store, private'
        response.headers['Vary']='Cookie'
        with connection() as con:
            business,table = get_business_table(slug, table_id, con)
            require_code(request,con,business['id'],table_id)
            row=con.execute('SELECT * FROM table_shared_carts WHERE business_id=? AND table_id=?',
                            (business['id'],table_id)).fetchone()
            if row is None:
                con.execute('BEGIN IMMEDIATE')
                row=initial(con,business['id'],table_id)
            return view(row,table)

    @app.post('/api/public/{slug}/tables/{table_id}/shared/mutate')
    async def shared_mutate(slug:str, table_id:str, data:Mutation, request:Request):
        same_origin(request)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            business,table=get_business_table(slug,table_id,con)
            require_code(request,con,business['id'],table_id)
            row=initial(con,business['id'],table_id)
            if row['status']!='open':
                raise HTTPException(409,'Este carrito ya está en proceso de envío')
            if row['revision']!=data.expected_revision:
                raise HTTPException(409,'Otro teléfono modificó el carrito. Actualiza y vuelve a intentarlo')
            lines=json.loads(row['lines_json'])
            if data.action=='add':
                if len(lines)>=30:
                    raise HTTPException(409,'Máximo 30 líneas por pedido compartido')
                if not data.product_id:
                    raise HTTPException(422,'Selecciona un producto')
                if len(set(data.extra_ids)) != len(data.extra_ids):
                    raise HTTPException(422,'Extra repetido')
                product=OrderLine(product_id=data.product_id,quantity=data.quantity,
                                  extra_ids=data.extra_ids,note=data.note)
                item,_=snapshot_lines(con,business['id'],[product])
                lines.append({
                    'id':str(uuid4()),'guest':data.guest.strip() or 'Invitado',
                    'product_id':data.product_id, 'quantity':data.quantity,
                    'extra_ids':data.extra_ids, 'note':data.note,
                    'name':item[0]['name'], 'extras':item[0]['extras'],
                    'subtotal_cents':item[0]['subtotal_cents']
                })
            else:
                if not data.line_id or not any(x['id']==data.line_id for x in lines):
                    raise HTTPException(404,'Producto del carrito no encontrado')
                lines=[x for x in lines if x['id']!=data.line_id]
            if sum(x['subtotal_cents'] for x in lines)>100000000:
                raise HTTPException(422,'El total supera el límite permitido')
            con.execute(
                """UPDATE table_shared_carts SET revision=revision+1,
                lines_json=?,updated_at=? WHERE business_id=? AND table_id=?""",
                (json.dumps(lines,ensure_ascii=False),now(),business['id'],table_id)
            )
            updated=view(initial(con,business['id'],table_id),table)
            channel=(business['id'],table_id)
        await broadcast(*channel)
        return updated

    @app.post('/api/public/{slug}/tables/{table_id}/shared/submit')
    async def shared_submit(slug:str, table_id:str, data:Submit, request:Request):
        same_origin(request)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            business,table=get_business_table(slug,table_id,con)
            require_code(request,con,business['id'],table_id)
            row=initial(con,business['id'],table_id)
            if row['status']=='submitted':
                return view(row,table)
            if row['status']=='open':
                if row['revision']!=data.expected_revision:
                    raise HTTPException(409,'El carrito cambió. Revisa el nuevo total antes de enviar')
                lines=json.loads(row['lines_json'])
                if not lines: raise HTTPException(422,'El carrito está vacío')
                payload_lines=[
                    OrderLine(product_id=x['product_id'],quantity=x['quantity'],
                              extra_ids=x['extra_ids'],note=x['note'])
                    for x in lines
                ]
                _,live_total=snapshot_lines(con,business['id'],payload_lines)
                if live_total!=sum(x['subtotal_cents'] for x in lines):
                    raise HTTPException(422,'Cambió el precio. Inicia un carrito nuevo o pide ayuda al personal')
                payload=OrderData(
                    table_id=table_id,mode='here',customer=data.customer.strip(),
                    lines=payload_lines,expected_total_cents=live_total,
                    payment_timing=data.payment_timing,client_key=row['session_id']
                ).model_dump()
                con.execute(
                    """UPDATE table_shared_carts
                    SET status='submitting',frozen_order_json=?,updated_at=?
                    WHERE business_id=? AND table_id=?""",
                    (json.dumps(payload,ensure_ascii=False),now(),business['id'],table_id)
                )
            else:
                payload=json.loads(row['frozen_order_json'])
            session_id=row['session_id']
            business_id=business['id']

        await broadcast(business_id,table_id)

        # The frozen payload and session UUID survive timeouts and restarts.
        # All phones retry the same operation and the same device fingerprint.
        try:
            result=await create_order(
                business_id,OrderData(**payload),public=True,
                device_hash=hashlib.sha256(('shared:'+session_id).encode()).hexdigest(),
                ip_hash=hashlib.sha256(
                    (request.client.host if request.client else 'unknown').encode()
                ).hexdigest()
            )
        except HTTPException as exc:
            if exc.status_code in (400,422):
                with connection() as con:
                    con.execute('BEGIN IMMEDIATE')
                    con.execute(
                        """UPDATE table_shared_carts SET status='open',revision=revision+1,
                        frozen_order_json=NULL,updated_at=?
                        WHERE business_id=? AND table_id=? AND session_id=?
                          AND status='submitting'""",
                        (now(),business_id,table_id,session_id)
                    )
                await broadcast(business_id,table_id)
            raise

        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute(
                """UPDATE table_shared_carts
                   SET status='submitted',order_id=?,folio=?,tracking_token=?,updated_at=?
                   WHERE business_id=? AND table_id=? AND session_id=?
                     AND status='submitting'""",
                (result['order']['id'],result['order']['folio'],
                 result['tracking_token'],now(),business_id,table_id,session_id)
            )
            business,table=get_business_table(slug,table_id,con)
            updated=view(initial(con,business_id,table_id),table)
        await broadcast(business_id,table_id)
        return updated

    @app.post('/api/public/{slug}/tables/{table_id}/shared/new')
    async def shared_new_round(slug:str,table_id:str,data:NewRound,request:Request):
        same_origin(request)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            business,table=get_business_table(slug,table_id,con)
            require_code(request,con,business['id'],table_id)
            row=initial(con,business['id'],table_id)
            if row['revision']!=data.expected_revision:
                raise HTTPException(409,'El estado del carrito cambió. Actualiza antes de continuar')
            if row['status']!='submitted':
                raise HTTPException(409,'No puedes borrar un pedido aún sin confirmar')
            con.execute(
                """UPDATE table_shared_carts SET session_id=?,revision=revision+1,
                status='open',lines_json='[]',frozen_order_json=NULL,
                order_id=NULL,folio=NULL,tracking_token=NULL,updated_at=?
                WHERE business_id=? AND table_id=?""",
                (str(uuid4()),now(),business['id'],table_id)
            )
            updated=view(initial(con,business['id'],table_id),table)
            channel=(business['id'],table_id)
        await broadcast(*channel)
        return updated
