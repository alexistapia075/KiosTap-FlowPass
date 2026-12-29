"""KiosTap finances v1: independent manual sales/expenses ledger and payment preferences."""
from __future__ import annotations
import hashlib, hmac, json
from datetime import datetime, timedelta, timezone as utc_timezone
from uuid import uuid4
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field, StrictInt

PAY_MODES = {'before', 'after', 'flexible'}
METHODS = {'cash', 'card', 'transfer'}

class Settings(BaseModel):
    payment_mode: str = 'before'

class ManualEntry(BaseModel):
    amount_cents: StrictInt = Field(gt=0, le=100000000)
    concept: str = Field(min_length=3, max_length=120)
    method: str = 'cash'
    client_key: str = Field(min_length=12, max_length=80)
    shift_id: str | None = None

def schema(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS kt_finance_settings(
      business_id TEXT PRIMARY KEY, payment_mode TEXT NOT NULL DEFAULT 'before',
      updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS kt_manual_entries(
      id TEXT PRIMARY KEY,business_id TEXT NOT NULL,actor_id TEXT NOT NULL,
      kind TEXT NOT NULL CHECK(kind IN ('sale','expense')),
      amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
      concept TEXT NOT NULL,method TEXT NOT NULL,shift_id TEXT,
      client_key TEXT NOT NULL,request_hash TEXT NOT NULL,created_at TEXT NOT NULL,
      UNIQUE(business_id,client_key));
    CREATE INDEX IF NOT EXISTS ix_kt_manual_business_date
    ON kt_manual_entries(business_id,created_at);
    CREATE INDEX IF NOT EXISTS ix_kt_payments_business_date
    ON restaurant_payments(business_id,created_at);
    CREATE INDEX IF NOT EXISTS ix_kt_refunds_business_date
    ON restaurant_refunds(business_id,created_at);
    CREATE INDEX IF NOT EXISTS ix_kt_cash_business_shift
    ON cash_events(business_id,shift_id);
    """)

def attach(app, connection, require_business, audit, now, timezone, secret):
    @app.get('/api/businesses/{bid}/finance/settings')
    def get_settings(bid:str, request:Request):
        require_business(request,bid,('owner','cashier'))
        with connection() as con:
            r=con.execute('SELECT payment_mode FROM kt_finance_settings WHERE business_id=?',(bid,)).fetchone()
            legacy=con.execute('SELECT qr_mode FROM businesses WHERE id=?',(bid,)).fetchone() if not r else None
        return {'payment_mode':r['payment_mode'] if r else ('after' if legacy and legacy['qr_mode']=='staff_approval' else 'before')}

    @app.put('/api/businesses/{bid}/finance/settings')
    def put_settings(bid:str, data:Settings, request:Request):
        actor,_=require_business(request,bid,('owner',))
        if data.payment_mode not in PAY_MODES: raise HTTPException(422,'Modalidad de cobro inválida')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            con.execute("""INSERT INTO kt_finance_settings VALUES(?,?,?)
            ON CONFLICT(business_id) DO UPDATE SET payment_mode=excluded.payment_mode,updated_at=excluded.updated_at""",
            (bid,data.payment_mode,now()))
            audit(con,bid,actor['id'],'payment_mode_updated',{'mode':data.payment_mode})
        return {'payment_mode':data.payment_mode}

    @app.post('/api/businesses/{bid}/finance/{kind}',status_code=201)
    def add_entry(bid:str, kind:str, data:ManualEntry, request:Request):
        if kind not in ('sale','expense'):raise HTTPException(404,'Movimiento inexistente')
        actor,_=require_business(request,bid,('owner','cashier') if kind=='sale' else ('owner',))
        if data.method not in METHODS:raise HTTPException(422,'Método inválido')
        if kind=='expense' and data.method!='cash':
            # Non-cash expense entries are supported, but do not move the physical till.
            pass
        concept=data.concept.strip()
        if len(concept)<3:raise HTTPException(422,'Escribe un concepto válido')
        payload=json.dumps([kind,data.amount_cents,concept,data.method,data.shift_id],
                           ensure_ascii=False,separators=(',',':'))
        fingerprint=hmac.new(secret,payload.encode(),hashlib.sha256).hexdigest()
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            old=con.execute('SELECT id,request_hash FROM kt_manual_entries WHERE business_id=? AND client_key=?',(bid,data.client_key)).fetchone()
            if old:
                if not hmac.compare_digest(old['request_hash'],fingerprint):
                    raise HTTPException(409,'Clave reutilizada con datos distintos')
                return {'ok':True,'id':old['id'],'replayed':True}
            shift=con.execute('SELECT id,opening_cents FROM shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()
            if not shift:raise HTTPException(409,'Abre un turno de caja primero')
            if data.shift_id!=shift['id']:raise HTTPException(409,'El turno cambió; actualiza antes de registrar')
            if kind=='expense' and data.method=='cash':
                balance=shift['opening_cents']+con.execute("""
                  SELECT coalesce(sum(CASE WHEN kind IN ('in','sale') THEN amount_cents ELSE -amount_cents END),0)
                  FROM cash_events WHERE business_id=? AND shift_id=?""",(bid,shift['id'])).fetchone()[0]
                if balance<data.amount_cents:raise HTTPException(409,'Efectivo insuficiente en caja')
            uid=str(uuid4());timestamp=now()
            con.execute('''INSERT INTO kt_manual_entries
            (id,business_id,actor_id,kind,amount_cents,concept,method,shift_id,client_key,request_hash,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (uid,bid,actor['id'],kind,data.amount_cents,concept,data.method,shift['id'],data.client_key,fingerprint,timestamp))
            if data.method=='cash':
                con.execute('INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)',
                    (str(uuid4()),shift['id'],bid,actor['id'],'sale' if kind=='sale' else 'out',
                     data.amount_cents,concept,timestamp,None))
            audit(con,bid,actor['id'],'manual_'+kind,
                {'entry_id':uid,'amount_cents':data.amount_cents,'concept':concept,'method':data.method})
        return {'ok':True,'id':uid,'replayed':False}

    @app.get('/api/businesses/{bid}/finance/entry/by-client-key/{client_key}')
    def verify_entry(bid:str,client_key:str,request:Request):
        require_business(request,bid,('owner','cashier'))
        if len(client_key)<12 or len(client_key)>80:raise HTTPException(422,'Clave inválida')
        with connection() as con:
            row=con.execute("""SELECT id,kind,amount_cents,concept,method,shift_id,created_at
            FROM kt_manual_entries WHERE business_id=? AND client_key=?""",(bid,client_key)).fetchone()
        return {'found':bool(row),'entry':dict(row) if row else None}

    @app.get('/api/businesses/{bid}/finance/trends')
    def trends(bid:str,request:Request,days:int=7,until:str|None=None):
        """Auditable daily series for the owner's charts, without invented sales.

        Reconciles the exact payment, refund, quick-sale and legacy-order ledgers
        used by the daily report. The range always uses business-local dates.
        """
        require_business(request,bid,('owner',))
        if days not in (7,30,90):raise HTTPException(422,'Selecciona 7, 30 o 90 días')
        return sales_series(bid,days,until)

    def sales_series(bid,days,until=None):
        if days not in (7,30,90,365):
            raise HTTPException(422,'Selecciona 7, 30 o 90 días')
        if until is None:
            end_date=datetime.now(timezone).date()
        else:
            try:
                end_date=datetime.strptime(until,'%Y-%m-%d').date()
                if end_date.isoformat()!=until:raise ValueError()
            except ValueError:
                raise HTTPException(422,'Fecha inválida')
        start_date=end_date-timedelta(days=days-1)
        start_local=datetime.combine(start_date,datetime.min.time(),tzinfo=timezone)
        end_local=datetime.combine(end_date+timedelta(days=1),datetime.min.time(),tzinfo=timezone)
        lower=start_local.astimezone(utc_timezone.utc).isoformat()
        upper=end_local.astimezone(utc_timezone.utc).isoformat()
        values={}
        for offset in range(days):
            d=(start_date+timedelta(days=offset)).isoformat()
            values[d]={'date':d,'gross_cents':0,'refunded_cents':0,
                       'expenses_cents':0,'net_sales_cents':0,'cashflow_after_expenses_cents':0}
        def local_date(ts):
            return datetime.fromisoformat(ts).astimezone(timezone).date().isoformat()
        def add(ts,field,amount):
            if ts:
                bucket=values.get(local_date(ts))
                if bucket is not None:
                    bucket[field]+=amount

        with connection() as con:
            for row in con.execute("""SELECT kind,amount_cents,created_at FROM kt_manual_entries
                    WHERE business_id=? AND created_at>=? AND created_at<?""",(bid,lower,upper)):
                add(row['created_at'],'gross_cents' if row['kind']=='sale' else 'expenses_cents',row['amount_cents'])
            for row in con.execute("""SELECT amount_cents,created_at FROM restaurant_payments
                    WHERE business_id=? AND created_at>=? AND created_at<?""",(bid,lower,upper)):
                add(row['created_at'],'gross_cents',row['amount_cents'])
            for row in con.execute("""SELECT amount_cents,created_at FROM restaurant_refunds
                    WHERE business_id=? AND created_at>=? AND created_at<?""",(bid,lower,upper)):
                add(row['created_at'],'refunded_cents',row['amount_cents'])
            # Only legacy orders add their total here. A payment-backed order
            # contributes via individual payments, including partial tenders.
            for row in con.execute("""SELECT o.total_cents,o.paid_at,o.refunded_at,
                EXISTS(SELECT 1 FROM restaurant_payments p
                       WHERE p.business_id=o.business_id AND p.order_id=o.id) AS has_tender
                FROM orders o WHERE o.business_id=? AND o.paid_at IS NOT NULL
                 AND o.status IN ('paid','ready','delivered')
                 AND ((o.paid_at>=? AND o.paid_at<?)
                    OR (o.refunded_at>=? AND o.refunded_at<?))""",
                 (bid,lower,upper,lower,upper)):
                if not row['has_tender']:
                    add(row['paid_at'],'gross_cents',row['total_cents'])
                    add(row['refunded_at'],'refunded_cents',row['total_cents'])

        series=list(values.values())
        for item in series:
            item['net_sales_cents']=item['gross_cents']-item['refunded_cents']
            item['cashflow_after_expenses_cents']=item['net_sales_cents']-item['expenses_cents']
        return {'days':days,'from':start_date.isoformat(),'until':end_date.isoformat(),
                'series':series,
                'totals':{k:sum(row[k] for row in series)
                          for k in ('gross_cents','refunded_cents','expenses_cents',
                                    'net_sales_cents','cashflow_after_expenses_cents')},
                'note':'Montos cobrados, no pedidos creados ni utilidad contable.'}

    @app.get('/api/businesses/{bid}/finance/summary')
    def summary(bid:str,request:Request,day:str|None=None):
        require_business(request,bid,('owner',))
        if day:
            try: datetime.strptime(day,'%Y-%m-%d')
            except ValueError:raise HTTPException(422,'Fecha inválida')
        else:day=datetime.now(timezone).strftime('%Y-%m-%d')
        # Manual entries are always stored with UTC timestamps. Query the exact
        # business-local day in UTC, without dropping older entries after 30k newer ones.
        start_local=datetime.strptime(day,'%Y-%m-%d').replace(tzinfo=timezone)
        start_utc=start_local.astimezone(utc_timezone.utc).isoformat()
        end_utc=(start_local+timedelta(days=1)).astimezone(utc_timezone.utc).isoformat()
        with connection() as con:
            entries=[dict(r) for r in con.execute(
                'SELECT kind,amount_cents,concept,method,created_at FROM kt_manual_entries WHERE business_id=? AND created_at>=? AND created_at<? ORDER BY created_at DESC',
                (bid,start_utc,end_utc))]
            payments=[dict(r) for r in con.execute(
                'SELECT order_id,method,amount_cents,tip_cents,created_at FROM restaurant_payments WHERE business_id=? AND created_at>=? AND created_at<?',
                (bid,start_utc,end_utc))]
            refunds=[dict(r) for r in con.execute("""SELECT r.amount_cents,r.tip_cents,r.created_at,p.method FROM restaurant_refunds r
                JOIN restaurant_payments p ON p.id=r.payment_id AND p.business_id=r.business_id
                WHERE r.business_id=? AND r.created_at>=? AND r.created_at<?""",(bid,start_utc,end_utc))]
            orders=[dict(r) for r in con.execute("""SELECT o.id,o.total_cents,o.paid_at,o.refunded_at,o.items,
                EXISTS(SELECT 1 FROM restaurant_payments p
                  WHERE p.business_id=o.business_id AND p.order_id=o.id) AS has_tender
            FROM orders o WHERE o.business_id=? AND o.paid_at IS NOT NULL
              AND o.status IN ('paid','ready','delivered')
              AND ((o.paid_at>=? AND o.paid_at<?)
                OR (o.refunded_at>=? AND o.refunded_at<?))""",
                (bid,start_utc,end_utc,start_utc,end_utc))]
            products=[dict(r) for r in con.execute('SELECT name FROM products WHERE business_id=?',(bid,))]
            shifts=con.execute('SELECT id,opening_cents,opened_at,closed_at,closing_cents FROM shifts WHERE business_id=? AND opened_at>=? AND opened_at<? ORDER BY opened_at DESC',
                (bid,start_utc,end_utc)).fetchall()
            local_day=lambda stamp:datetime.fromisoformat(stamp).astimezone(timezone).strftime('%Y-%m-%d')
            # Attribute each whole-shift reconciliation to its OPENING business day.
            # An overnight shift must never be presented twice (open date and close date).
            selected_shifts=[sh for sh in shifts if local_day(sh['opened_at'])==day]
            shift_ids=[sh['id'] for sh in selected_shifts]
            selected_events=[dict(r) for r in con.execute(
                'SELECT shift_id,kind,amount_cents FROM cash_events WHERE business_id=? AND shift_id IN ('+
                ','.join('?' for _ in shift_ids)+')',(bid,*shift_ids))] if shift_ids else []

        selected=entries
        manual_sales=sum(x['amount_cents'] for x in selected if x['kind']=='sale')
        expenses=sum(x['amount_cents'] for x in selected if x['kind']=='expense')
        methods={name:{'method':name,'gross_cents':0,'refunded_cents':0,'expenses_cents':0,'tips_cents':0,'refunded_tips_cents':0}
                 for name in ('cash','card','transfer')}
        for entry in selected:
            target=methods[entry['method']]
            target['gross_cents' if entry['kind']=='sale' else 'expenses_cents']+=entry['amount_cents']
        for o in orders:
            if not o['has_tender'] and local_day(o['paid_at'])==day:
                methods['cash']['gross_cents']+=o['total_cents']
            if o['refunded_at'] and not o['has_tender'] and local_day(o['refunded_at'])==day:
                methods['cash']['refunded_cents']+=o['total_cents']
        for payment in payments:
            if local_day(payment['created_at'])==day:
                methods[payment['method']]['gross_cents']+=payment['amount_cents']
                methods[payment['method']]['tips_cents']+=payment['tip_cents']
        for refund in refunds:
            if local_day(refund['created_at'])==day:
                methods[refund['method']]['refunded_cents']+=refund['amount_cents']
                methods[refund['method']]['refunded_tips_cents']+=refund['tip_cents']
        for item in methods.values():
            item['net_cents']=item['gross_cents']-item['refunded_cents']
        gross=sum(m['gross_cents'] for m in methods.values())
        returned=sum(m['refunded_cents'] for m in methods.values())
        tips=sum(m['tips_cents'] for m in methods.values())
        tip_returns=sum(m['refunded_tips_cents'] for m in methods.values())
        shift_movements={}
        for ev in selected_events:
            shift_movements[ev['shift_id']]=shift_movements.get(ev['shift_id'],0)+(
                ev['amount_cents'] if ev['kind'] in ('sale','in') else -ev['amount_cents'])
        cash_reconciliations=[]
        for sh in selected_shifts:
            expected=sh['opening_cents']+shift_movements.get(sh['id'],0)
            cash_reconciliations.append({'shift_id':sh['id'],
                'opened_at':sh['opened_at'],'closed_at':sh['closed_at'],
                'opening_cents':sh['opening_cents'],'expected_cents':expected,
                'counted_cents':sh['closing_cents'],
                'difference_cents':sh['closing_cents']-expected if sh['closing_cents'] is not None else None})
        cash_reconciliation=cash_reconciliations[0] if cash_reconciliations else None
        product_totals={}
        for o in orders:
            if o['refunded_at'] and local_day(o['refunded_at'])<=day:continue
            if local_day(o['paid_at'])!=day:continue
            for line in json.loads(o['items']):
                key=line.get('name','Sin nombre')
                t=product_totals.setdefault(key,{'name':key,'quantity':0,'sales_cents':0})
                t['quantity']+=line.get('quantity',0)
                t['sales_cents']+=line.get('subtotal_cents',0)
        ranked=sorted(product_totals.values(),key=lambda p:-p['quantity'])
        unseen=[{'name':r['name'],'quantity':0,'sales_cents':0} for r in products if r['name'] not in product_totals]
        return {'date':day,'current_date':datetime.now(timezone).strftime('%Y-%m-%d'),'gross_cents':gross,'refunded_cents':returned,'net_sales_cents':gross-returned,
          'manual_sales_cents':manual_sales,'expenses_cents':expenses,
          'by_method':list(methods.values()),
          'tips_cents':tips,'refunded_tips_cents':tip_returns,'net_tips_cents':tips-tip_returns,
          'cash_reconciliation':cash_reconciliation,
          'cash_reconciliations':cash_reconciliations,
          'cashflow_after_expenses_cents':gross-returned-expenses,
          'profit_is_estimate':True,'profit_cents':None,
          'top_products':ranked[:10],'least_products':sorted(ranked+unseen,key=lambda p:(p['quantity'],p['name']))[:10],
          'manual_entries':selected[:100],
          'note':'Ingresos por ventas sin propinas; el efectivo esperado sí incluye propinas en caja. Flujo parcial, no utilidad contable.'}

    return sales_series
