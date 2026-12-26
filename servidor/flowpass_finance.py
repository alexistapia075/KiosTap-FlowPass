"""Standalone FlowPass point of sale and segregated till. No payment processing.

Every operation is guarded by session membership and FlowPass entitlement. This
module does NOT use or modify KiosTap's orders, cash_events, or shifts tables.
"""
from __future__ import annotations
import json
from datetime import datetime, date, timezone
from os import getenv
from zoneinfo import ZoneInfo
from uuid import uuid4
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

class ServicePrice(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    price_cents: int = Field(ge=0, le=100000000)
    minutes: int = Field(default=30, ge=1, le=240)

class ShiftOpen(BaseModel):
    opening_cents: int = Field(ge=0, le=100000000)

class ShiftClose(BaseModel):
    counted_cents: int = Field(ge=0, le=100000000)

class ShiftMovement(BaseModel):
    kind: str = Field(pattern='^(in|out)$')
    amount_cents: int = Field(gt=0, le=100000000)
    note: str = Field(min_length=3, max_length=180)

class CommissionRule(BaseModel):
    professional_id: str = Field(min_length=1, max_length=70)
    rate_bps: int = Field(ge=0, le=10000)

class Charge(BaseModel):
    service_id: str = Field(min_length=1, max_length=80)
    ticket_id: str | None = Field(default=None, max_length=80)
    customer: str = Field(default='', max_length=70)
    method: str = Field(pattern='^(cash|card|transfer)$')
    received_cents: int | None = Field(default=None, ge=0, le=100000000)
    client_key: str = Field(min_length=16, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')
    extra_service_ids: list[str] = Field(default_factory=list, max_length=7)
    discount_cents: int = Field(default=0, ge=0, le=100000000)
    tip_cents: int = Field(default=0, ge=0, le=100000000)
    customer_id: str | None = Field(default=None, max_length=80)
    professional_id: str | None = Field(default=None, max_length=70)

class ProfessionalPayout(BaseModel):
    professional_id: str = Field(min_length=1, max_length=70)
    amount_cents: int = Field(gt=0, le=100000000)
    method: str = Field(pattern='^(cash|card|transfer)$')
    reference: str = Field(min_length=3, max_length=90)
    note: str = Field(default='', max_length=180)

class BusinessExpense(BaseModel):
    category: str = Field(pattern='^(insumos|renta|servicios|equipo|otros)$')
    description: str = Field(min_length=3, max_length=180)
    amount_cents: int = Field(gt=0, le=100000000)
    method: str = Field(pattern='^(cash|card|transfer)$')
    reference: str = Field(min_length=3, max_length=90)

class Customer(BaseModel):
    name: str = Field(min_length=2, max_length=70)

class Refund(BaseModel):
    reason: str = Field(min_length=8, max_length=180)


def attach_flowpass_finance(app, connection, require_business, require_license, audit, now, require_tier=lambda bid,tier: None):
    with connection() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS fp_services(
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL, name TEXT NOT NULL,
            price_cents INTEGER NOT NULL, minutes INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
            UNIQUE(business_id,name), FOREIGN KEY(business_id) REFERENCES businesses(id));
        CREATE TABLE IF NOT EXISTS fp_shifts(
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL, actor_id TEXT NOT NULL,
            opening_cents INTEGER NOT NULL, opened_at TEXT NOT NULL,
            closed_at TEXT, counted_cents INTEGER);
        CREATE UNIQUE INDEX IF NOT EXISTS ix_fp_open_shift ON fp_shifts(business_id) WHERE closed_at IS NULL;
        CREATE TABLE IF NOT EXISTS fp_sales(
            id TEXT PRIMARY KEY,business_id TEXT NOT NULL,shift_id TEXT NOT NULL,
            service_id TEXT NOT NULL,service_name TEXT NOT NULL,amount_cents INTEGER NOT NULL,
            customer TEXT NOT NULL DEFAULT '',ticket_id TEXT,method TEXT NOT NULL,
            received_cents INTEGER, status TEXT NOT NULL DEFAULT 'paid',
            client_key TEXT NOT NULL, created_at TEXT NOT NULL,actor_id TEXT NOT NULL,
            refunded_at TEXT, refund_shift_id TEXT,refund_reason TEXT,
            UNIQUE(business_id,client_key));
        CREATE UNIQUE INDEX IF NOT EXISTS ix_fp_paid_ticket ON fp_sales(business_id,ticket_id) WHERE ticket_id IS NOT NULL AND status='paid';
        CREATE INDEX IF NOT EXISTS ix_fp_sales_business ON fp_sales(business_id,created_at);
        CREATE TABLE IF NOT EXISTS fp_customers(
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL, name TEXT NOT NULL,
            created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_fp_customers_business ON fp_customers(business_id,name);
        CREATE TABLE IF NOT EXISTS fp_sale_items(
            sale_id TEXT NOT NULL, service_id TEXT NOT NULL,service_name TEXT NOT NULL,
            price_cents INTEGER NOT NULL,position INTEGER NOT NULL,
            PRIMARY KEY(sale_id,service_id),FOREIGN KEY(sale_id) REFERENCES fp_sales(id));
        CREATE TABLE IF NOT EXISTS fp_commission_rules(
            business_id TEXT NOT NULL,professional_id TEXT NOT NULL,rate_bps INTEGER NOT NULL,
            updated_at TEXT NOT NULL,PRIMARY KEY(business_id,professional_id));
        CREATE TABLE IF NOT EXISTS fp_cash_movements(
            id TEXT PRIMARY KEY,business_id TEXT NOT NULL,shift_id TEXT NOT NULL,actor_id TEXT NOT NULL,
            kind TEXT NOT NULL,amount_cents INTEGER NOT NULL,note TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS fp_professional_payouts(
            id TEXT PRIMARY KEY, business_id TEXT NOT NULL, professional_id TEXT NOT NULL,
            amount_cents INTEGER NOT NULL CHECK(amount_cents>0), method TEXT NOT NULL,
            reference TEXT NOT NULL, note TEXT NOT NULL, actor_id TEXT NOT NULL,created_at TEXT NOT NULL,
            UNIQUE(business_id,reference));
        CREATE TABLE IF NOT EXISTS fp_business_expenses(
            id TEXT PRIMARY KEY,business_id TEXT NOT NULL,category TEXT NOT NULL,
            description TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>0),
            method TEXT NOT NULL,reference TEXT NOT NULL,actor_id TEXT NOT NULL,created_at TEXT NOT NULL,
            UNIQUE(business_id,reference));
        ''')
        # Additive migration: existing installations and old fp_sales rows remain intact.
        columns={r['name'] for r in con.execute('PRAGMA table_info(fp_sales)')}
        for column,definition in {
            'subtotal_cents':'INTEGER NOT NULL DEFAULT 0',
            'discount_cents':'INTEGER NOT NULL DEFAULT 0',
            'tip_cents':'INTEGER NOT NULL DEFAULT 0',
            'customer_id':'TEXT',
            'professional_id':'TEXT',
            'professional_name':'TEXT',
            'commission_rate_bps':'INTEGER NOT NULL DEFAULT 0',
            'commission_cents':'INTEGER NOT NULL DEFAULT 0'
        }.items():
            if column not in columns:
                con.execute('ALTER TABLE fp_sales ADD COLUMN '+column+' '+definition)
        con.execute('UPDATE fp_sales SET subtotal_cents=amount_cents WHERE subtotal_cents=0 AND amount_cents>0 AND discount_cents=0 AND tip_cents=0')

    def auth(req, bid, owner=False):
        user, _ = require_business(req,bid,('owner',) if owner else ('owner','cashier'))
        require_license(bid)
        return user

    def services(con,bid):
        # Queue categories (for example "Atención general") are not billable
        # products. Do not silently create $0 catalogue items when settings
        # or the queue is viewed.
        return [dict(r) for r in con.execute(
            "SELECT * FROM fp_services WHERE business_id=? AND enabled=1 "
            "AND NOT (name='Atención general' AND price_cents=0) "
            "ORDER BY name COLLATE NOCASE",(bid,)).fetchall()]

    def ensure_service_not_in_use(con,bid,sid,name):
        # A booked appointment stores the service name as a historical
        # snapshot and check-in verifies it against configured queue names.
        # Renaming/removing it would strand the customer's reservation.
        # Checked-in appointments are guarded by their active queue tickets;
        # old completed check-ins should not block edits forever.
        if con.execute("SELECT 1 FROM fp_appointments WHERE business_id=? AND service_id=? AND status='booked' LIMIT 1",
                       (bid,sid)).fetchone():
            raise HTTPException(409,'El servicio tiene citas pendientes. Termina o cancela esas citas antes de cambiar su nombre o quitarlo.')
        if con.execute("SELECT 1 FROM flowpass_tickets WHERE business_id=? AND service=? AND status IN ('waiting','called','serving') LIMIT 1",
                       (bid,name)).fetchone():
            raise HTTPException(409,'Hay turnos activos con este servicio. Finalízalos antes de cambiar su nombre o quitarlo.')

    def update_queue_catalog(con,bid,old_name,new_name):
        row=con.execute('SELECT services FROM flowpass_settings WHERE business_id=?',(bid,)).fetchone()
        if not row:return
        names=json.loads(row['services'])
        if old_name in names:
            idx=names.index(old_name)
            if new_name is None:
                names.pop(idx)
            else:
                names[idx]=new_name
        elif new_name is not None:
            if len(names)>=12:
                raise HTTPException(409,'La lista de turnos tiene 12 categorías. Edita la configuración de turnos antes de agregar otra.')
            names.append(new_name)
        if len(set(n.casefold() for n in names))!=len(names):
            raise HTTPException(409,'El nombre ya existe como motivo de atención en turnos')
        if not names:names=['Atención general']
        con.execute('UPDATE flowpass_settings SET services=?,updated_at=? WHERE business_id=?',
                    (json.dumps(names,ensure_ascii=False),now(),bid))

    def open_shift(con,bid):
        return con.execute('SELECT * FROM fp_shifts WHERE business_id=? AND closed_at IS NULL',(bid,)).fetchone()

    def expected(con, shift):
        if shift is None:return 0
        sid=shift['id']
        total=shift['opening_cents']
        total += con.execute("SELECT COALESCE(SUM(amount_cents),0) FROM fp_sales WHERE shift_id=? AND method='cash'",(sid,)).fetchone()[0]
        total -= con.execute("SELECT COALESCE(SUM(amount_cents),0) FROM fp_sales WHERE refund_shift_id=? AND method='cash' AND status='refunded'",(sid,)).fetchone()[0]
        total += con.execute("SELECT COALESCE(SUM(CASE WHEN kind='in' THEN amount_cents ELSE -amount_cents END),0) FROM fp_cash_movements WHERE shift_id=?",(sid,)).fetchone()[0]
        return total

    def shift_breakdown(con, shift):
        if shift is None:return None
        sid=shift['id']
        # Cash entering a drawer stays attributed to its original shift even if refunded later.
        methods={r['method']:r['total'] for r in con.execute(
            'SELECT method,COALESCE(SUM(amount_cents),0) total FROM fp_sales WHERE business_id=? AND shift_id=? GROUP BY method',
            (shift['business_id'],sid))}
        refunds={r['method']:r['total'] for r in con.execute(
            "SELECT method,COALESCE(SUM(amount_cents),0) total FROM fp_sales WHERE business_id=? AND refund_shift_id=? AND status='refunded' GROUP BY method",
            (shift['business_id'],sid))}
        moves={r['kind']:r['total'] for r in con.execute(
            'SELECT kind,COALESCE(SUM(amount_cents),0) total FROM fp_cash_movements WHERE business_id=? AND shift_id=? GROUP BY kind',
            (shift['business_id'],sid))}
        cash=methods.get('cash',0);cash_refunds=refunds.get('cash',0)
        exp=shift['opening_cents']+cash-cash_refunds+moves.get('in',0)-moves.get('out',0)
        return {'id':sid,'opened_at':shift['opened_at'],'closed_at':shift['closed_at'],
                'opening_cents':shift['opening_cents'],'counted_cents':shift['counted_cents'],
                'cash_sales_cents':cash,'card_sales_cents':methods.get('card',0),
                'transfer_sales_cents':methods.get('transfer',0),
                'cash_refunds_cents':cash_refunds,'other_refunds_cents':sum(refunds.values())-cash_refunds,
                'cash_in_cents':moves.get('in',0),'cash_out_cents':moves.get('out',0),
                'expected_cents':exp,
                'difference_cents':None if shift['counted_cents'] is None else shift['counted_cents']-exp}

    def commission_balance(con, bid, professional_id):
        """Single authoritative balance for both statements and payment validation.

        Only paid (non-refunded) sales contribute. Historical commission snapshots
        remain unchanged when the current rate is edited. All values are cents.
        """
        earned = con.execute("""SELECT COALESCE(SUM(commission_cents),0)
            FROM fp_sales WHERE business_id=? AND professional_id=? AND status='paid'""",
            (bid,professional_id)).fetchone()[0]
        paid = con.execute("""SELECT COALESCE(SUM(amount_cents),0)
            FROM fp_professional_payouts WHERE business_id=? AND professional_id=?""",
            (bid,professional_id)).fetchone()[0]
        earned,paid = int(earned or 0),int(paid or 0)
        return earned,paid,earned-paid

    def commission_summary(con,bid):
        pros=[dict(r) for r in con.execute('SELECT id,name,active FROM fp_professionals WHERE business_id=? ORDER BY name',(bid,))]
        rates={r['professional_id']:r['rate_bps'] for r in con.execute('SELECT professional_id,rate_bps FROM fp_commission_rules WHERE business_id=?',(bid,))}
        counts={r['professional_id']:dict(r) for r in con.execute("""
            SELECT professional_id,COUNT(*) sale_count,COALESCE(SUM(amount_cents-tip_cents),0) service_revenue_cents
            FROM fp_sales WHERE business_id=? AND status='paid' AND professional_id IS NOT NULL GROUP BY professional_id""",(bid,))}
        result=[]
        for pro in pros:
            earned,paid,due=commission_balance(con,bid,pro['id'])
            result.append({**pro,'paid_cents':paid,'due_cents':due,
                'rate_bps':rates.get(pro['id'],0),
                'sale_count':counts.get(pro['id'],{}).get('sale_count',0),
                'service_revenue_cents':counts.get(pro['id'],{}).get('service_revenue_cents',0),
                'commission_cents':earned})
        return result

    @app.put('/api/flowpass/businesses/{bid}/finance/commissions')
    def set_commission(bid:str,body:CommissionRule,request:Request):
        user=auth(request,bid,True)
        require_tier(bid,'negocio')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            pro=con.execute('SELECT id FROM fp_professionals WHERE id=? AND business_id=?',(body.professional_id,bid)).fetchone()
            if not pro:raise HTTPException(404,'Profesional inexistente')
            con.execute('''INSERT INTO fp_commission_rules(business_id,professional_id,rate_bps,updated_at)
              VALUES(?,?,?,?) ON CONFLICT(business_id,professional_id)
              DO UPDATE SET rate_bps=excluded.rate_bps,updated_at=excluded.updated_at''',
              (bid,body.professional_id,body.rate_bps,now()))
            audit(con,bid,user['id'],'flowpass_commission_rate',{'professional_id':body.professional_id,'rate_bps':body.rate_bps})
        return {'ok':True}

    @app.post('/api/flowpass/businesses/{bid}/finance/payouts',status_code=201)
    def add_payout(bid:str,body:ProfessionalPayout,request:Request):
        user=auth(request,bid,True)
        require_tier(bid,'negocio')
        ref=body.reference.strip()
        if not ref: raise HTTPException(422,'Referencia obligatoria')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            pro=con.execute('SELECT id,name FROM fp_professionals WHERE id=? AND business_id=?',(body.professional_id,bid)).fetchone()
            if not pro:raise HTTPException(404,'Profesional inexistente')
            if con.execute('SELECT 1 FROM fp_professional_payouts WHERE business_id=? AND reference=?',(bid,ref)).fetchone():
                raise HTTPException(409,'Referencia de pago ya registrada')
            earned,paid,due=commission_balance(con,bid,pro['id'])
            if due<=0:raise HTTPException(409,'Este profesional no tiene comisiones pendientes. Actualiza el estado de cuenta.')
            if body.amount_cents>due:raise HTTPException(409,'El pago supera las comisiones pendientes')
            shift=open_shift(con,bid) if body.method=='cash' else None
            if body.method=='cash' and (not shift or expected(con,shift)<body.amount_cents):
                raise HTTPException(409,'Abre caja y verifica que haya efectivo suficiente')
            ident=str(uuid4())
            con.execute('INSERT INTO fp_professional_payouts VALUES(?,?,?,?,?,?,?,?,?)',(ident,bid,pro['id'],body.amount_cents,body.method,ref,body.note.strip(),user['id'],now()))
            if shift:
                con.execute('INSERT INTO fp_cash_movements VALUES(?,?,?,?,?,?,?,?)',(str(uuid4()),bid,shift['id'],user['id'],'out',body.amount_cents,'Pago comisión: '+pro['name'],now()))
            audit(con,bid,user['id'],'flowpass_commission_payout',{'professional_id':pro['id'],'amount_cents':body.amount_cents,'reference':ref})
        return {'ok':True,'id':ident}

    @app.post('/api/flowpass/businesses/{bid}/finance/expenses',status_code=201)
    def add_expense(bid:str,body:BusinessExpense,request:Request):
        user=auth(request,bid,True)
        ref=body.reference.strip()
        if not ref:raise HTTPException(422,'Referencia obligatoria')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            if con.execute('SELECT 1 FROM fp_business_expenses WHERE business_id=? AND reference=?',(bid,ref)).fetchone():
                raise HTTPException(409,'Referencia de gasto ya registrada')
            shift=open_shift(con,bid) if body.method=='cash' else None
            if body.method=='cash' and (not shift or expected(con,shift)<body.amount_cents):
                raise HTTPException(409,'Abre caja y verifica que haya efectivo suficiente')
            ident=str(uuid4())
            con.execute('INSERT INTO fp_business_expenses VALUES(?,?,?,?,?,?,?,?,?)',(ident,bid,body.category,body.description.strip(),body.amount_cents,body.method,ref,user['id'],now()))
            if shift:
                con.execute('INSERT INTO fp_cash_movements VALUES(?,?,?,?,?,?,?,?)',(str(uuid4()),bid,shift['id'],user['id'],'out',body.amount_cents,'Gasto: '+body.description.strip()[:120],now()))
            audit(con,bid,user['id'],'flowpass_business_expense',{'expense_id':ident,'amount_cents':body.amount_cents,'category':body.category})
        return {'ok':True,'id':ident}

    @app.get('/api/flowpass/businesses/{bid}/finance/reports')
    def finance_reports(bid:str,request:Request,from_day:date|None=None,to_day:date|None=None):
        auth(request,bid)
        if (from_day and to_day and from_day>to_day):raise HTTPException(422,'Fechas inválidas')
        with connection() as con:
            where=['business_id=?'];args=[bid]
            zone = ZoneInfo(getenv('MESA_BUSINESS_TIMEZONE', 'America/Mexico_City'))
            # Narrow by UTC date, then apply exact business dates before aggregation.
            if from_day:
                where.append("date(created_at)>=date(?, '-1 day')")
                args.append(from_day.isoformat())
            if to_day:
                where.append("date(created_at)<=date(?, '+1 day')")
                args.append(to_day.isoformat())
            rows = con.execute('SELECT * FROM fp_sales WHERE '+' AND '.join(where)+' ORDER BY created_at DESC', args)
            daily={}
            for sale in rows:
                stamp = datetime.fromisoformat(sale['created_at'])
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                local_day = stamp.astimezone(zone).date()
                if (from_day and local_day < from_day) or (to_day and local_day > to_day):
                    continue
                day = local_day.isoformat()
                d=daily.setdefault(day,{'day':day,'net_cents':0,'count':0,'tips_cents':0,'discounts_cents':0,'refunded_cents':0,'cash_cents':0,'card_cents':0,'transfer_cents':0,'commissions_cents':0})
                if sale['status']=='paid':
                    d['net_cents']+=sale['amount_cents'];d['count']+=1;d['tips_cents']+=sale['tip_cents'];d['discounts_cents']+=sale['discount_cents'];d['commissions_cents']+=sale['commission_cents'];d[sale['method']+'_cents']+=sale['amount_cents']
                else:d['refunded_cents']+=sale['amount_cents']
            try:
                require_tier(bid,'negocio')
                advanced=True
            except HTTPException:
                advanced=False
            if not advanced:
                daily=[{'day':d['day'],'net_cents':d['net_cents'],'count':d['count']} for d in daily.values()]
                return {'from_day':str(from_day) if from_day else None,'to_day':str(to_day) if to_day else None,
                        'level':'basic','daily':sorted(daily,key=lambda x:x['day'],reverse=True),
                        'totals':{'net_cents':sum(d['net_cents'] for d in daily),'count':sum(d['count'] for d in daily)}}
            return {'from_day':str(from_day) if from_day else None,'to_day':str(to_day) if to_day else None,
                    'basis':'Fecha de venta; una devolución retira esa venta de los ingresos vigentes. No es un flujo bancario conciliado.',
                    'daily':sorted(daily.values(),key=lambda x:x['day'],reverse=True),
                    'totals':{key:sum(row[key] for row in daily.values()) for key in ('net_cents','count','tips_cents','discounts_cents','refunded_cents','cash_cents','card_cents','transfer_cents','commissions_cents')}}

    def sale_view(row):return dict(row)

    @app.post('/api/flowpass/businesses/{bid}/finance/customers',status_code=201)
    def customer_add(bid:str, body:Customer, request:Request):
        user=auth(request,bid)
        name=body.name.strip()
        if len(name)<2:raise HTTPException(422,'Escribe un nombre válido')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            cid=str(uuid4())
            con.execute('INSERT INTO fp_customers(id,business_id,name,created_at) VALUES (?,?,?,?)',(cid,bid,name,now()))
            audit(con,bid,user['id'],'flowpass_customer_added',{'customer_id':cid})
            return {'id':cid,'name':name}


    @app.get('/api/flowpass/businesses/{bid}/finance')
    def financial_dashboard(bid:str, request:Request):
        auth(request,bid)
        try:
            auth(request,bid,True)
            manager=True
        except HTTPException:
            manager=False
        with connection() as con:
            svc=services(con,bid)
            shift=con.execute('SELECT * FROM fp_shifts WHERE business_id=? ORDER BY opened_at DESC LIMIT 1',(bid,)).fetchone()
            rows=[sale_view(r) for r in con.execute('SELECT * FROM fp_sales WHERE business_id=? ORDER BY created_at DESC LIMIT 300',(bid,))]
            items=con.execute('SELECT i.* FROM fp_sale_items i JOIN fp_sales s ON s.id=i.sale_id WHERE s.business_id=? ORDER BY i.position',(bid,)).fetchall()
            items_by_sale={}
            for item in items:items_by_sale.setdefault(item['sale_id'],[]).append(dict(item))
            for row in rows:
                row['items']=items_by_sale.get(row['id']) or [{'service_id':row['service_id'],'service_name':row['service_name'],'price_cents':row['subtotal_cents'] or row['amount_cents'],'position':0}]
            customers=[dict(r) for r in con.execute('''SELECT c.id,c.name,c.created_at,COUNT(s.id) visits,COALESCE(SUM(s.amount_cents),0) spent_cents,MAX(s.created_at) last_visit
                FROM fp_customers c LEFT JOIN fp_sales s ON s.customer_id=c.id AND s.business_id=c.business_id AND s.status='paid'
                WHERE c.business_id=? GROUP BY c.id ORDER BY c.name COLLATE NOCASE LIMIT 500''',(bid,)).fetchall()]
            movements=[dict(r) for r in con.execute('SELECT * FROM fp_cash_movements WHERE business_id=? ORDER BY created_at DESC LIMIT 100',(bid,))]
            shifts=[dict(r) for r in con.execute('SELECT * FROM fp_shifts WHERE business_id=? ORDER BY opened_at DESC LIMIT 30',(bid,))]
            shift_history=[shift_breakdown(con,row) for row in shifts]
            try:
                require_tier(bid,'negocio')
                commission_staff=commission_summary(con,bid)
            except HTTPException:
                commission_staff=[]
            stats=con.execute('''SELECT COALESCE(SUM(CASE WHEN status='paid' THEN amount_cents ELSE 0 END),0) net,
                    COALESCE(SUM(CASE WHEN status='refunded' THEN amount_cents ELSE 0 END),0) refunded,
                    SUM(CASE WHEN status='paid' THEN 1 ELSE 0 END) count,
                    COALESCE(SUM(CASE WHEN status='paid' THEN discount_cents ELSE 0 END),0) discounts,
                    COALESCE(SUM(CASE WHEN status='paid' THEN tip_cents ELSE 0 END),0) tips FROM fp_sales WHERE business_id=?''',(bid,)).fetchone()
            expenses=[dict(r) for r in con.execute('SELECT * FROM fp_business_expenses WHERE business_id=? ORDER BY created_at DESC LIMIT 200',(bid,))] if manager else []
            payouts=[dict(r) for r in con.execute('SELECT * FROM fp_professional_payouts WHERE business_id=? ORDER BY created_at DESC LIMIT 200',(bid,))] if commission_staff and manager else []
            all_expenses=con.execute('SELECT COALESCE(SUM(amount_cents),0) FROM fp_business_expenses WHERE business_id=?',(bid,)).fetchone()[0]
            all_commissions=con.execute("SELECT COALESCE(SUM(commission_cents),0) FROM fp_sales WHERE business_id=? AND status='paid'",(bid,)).fetchone()[0]
            return {'expenses':expenses,'payouts':payouts,'expense_total_cents':all_expenses if manager else 0,
                    'commission_cost_cents':all_commissions if manager else 0,
                    'services':svc,'customers':customers,'shift':dict(shift) if shift else None,
                    'expected_cents':expected(con,shift),'sales':rows,'movements':movements,
                    'shift_breakdown':shift_history[0] if shift_history else None,'shift_history':shift_history,
                    'commission_staff':commission_staff,
                    'commission_totals':{'earned_cents':sum(p['commission_cents'] for p in commission_staff),
                       'paid_cents':sum(p['paid_cents'] for p in commission_staff),
                       'due_cents':sum(p['due_cents'] for p in commission_staff)} if manager else None,
                    'totals':{'net_cents':stats['net'],'refunded_cents':stats['refunded'],'count':stats['count'] or 0,'discounts_cents':stats['discounts'],'tips_cents':stats['tips']}}

    @app.post('/api/flowpass/businesses/{bid}/finance/services',status_code=201)
    def service_add(bid:str, body:ServicePrice, request:Request):
        user=auth(request,bid,True)
        name=body.name.strip()
        if name.casefold()=='atención general':
            raise HTTPException(422,'Atención general es una categoría para turnos, no un servicio cobrable. Usa un nombre específico.')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            if len(services(con,bid))>=12:
                raise HTTPException(409,'Máximo 12 servicios cobrables')
            old=next((r for r in con.execute('SELECT * FROM fp_services WHERE business_id=?',(bid,)).fetchall()
                      if r['name'].casefold()==name.casefold()),None)
            if old and old['enabled']:
                raise HTTPException(409,'Servicio ya registrado')
            if old:
                con.execute('UPDATE fp_services SET enabled=1,name=?,price_cents=?,minutes=? WHERE business_id=? AND id=?',
                            (name,body.price_cents,body.minutes,bid,old['id']))
                sid=old['id']
            else:
                sid=str(uuid4())
                con.execute('INSERT INTO fp_services(id,business_id,name,price_cents,minutes) VALUES(?,?,?,?,?)',
                            (sid,bid,name,body.price_cents,body.minutes))
            row=con.execute('SELECT * FROM flowpass_settings WHERE business_id=?',(bid,)).fetchone()
            if row:
                names=json.loads(row['services'])
                if name.casefold() in (entry.casefold() for entry in names) and name not in names:
                    raise HTTPException(409,'La categoría de turnos ya existe con una escritura diferente')
                if name not in names:
                    if len(names)>=12:
                        raise HTTPException(409,'Máximo 12 categorías de turnos. Ajusta las categorías antes de agregar un servicio.')
                    names.append(name)
                    con.execute('UPDATE flowpass_settings SET services=?,updated_at=? WHERE business_id=?',
                                (json.dumps(names,ensure_ascii=False),now(),bid))
            else:
                con.execute('INSERT INTO flowpass_settings(business_id,enabled,business_type,service_minutes,stations,services,updated_at) VALUES (?,?,?,?,?,?,?)',
                            (bid,0,'general',15,1,json.dumps(['Atención general',name],ensure_ascii=False),now()))
            audit(con,bid,user['id'],'flowpass_service_added',{'id':sid,'name':name,'price_cents':body.price_cents})
            return {'id':sid}

    @app.put('/api/flowpass/businesses/{bid}/finance/services/{sid}')
    def service_update(bid:str,sid:str,body:ServicePrice,request:Request):
        user=auth(request,bid,True)
        name=body.name.strip()
        if name.casefold()=='atención general':
            raise HTTPException(422,'Atención general solo es una categoría de la fila.')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            old=con.execute('SELECT * FROM fp_services WHERE id=? AND business_id=? AND enabled=1',(sid,bid)).fetchone()
            if not old:
                raise HTTPException(404,'Servicio inexistente o desactivado')
            renamed=name!=old['name']
            if renamed:
                clash=next((r for r in con.execute('SELECT id,name FROM fp_services WHERE business_id=? AND id!=?',(bid,sid))
                            if r['name'].casefold()==name.casefold()),None)
                if clash:raise HTTPException(409,'Ya existe un servicio con ese nombre')
                ensure_service_not_in_use(con,bid,sid,old['name'])
                update_queue_catalog(con,bid,old['name'],name)
            con.execute('UPDATE fp_services SET name=?,price_cents=?,minutes=? WHERE id=? AND business_id=?',
                        (name,body.price_cents,body.minutes,sid,bid))
            audit(con,bid,user['id'],'flowpass_service_updated',
                  {'service_id':sid,'old_name':old['name'],'name':name,'price_cents':body.price_cents,'minutes':body.minutes})
        return {'ok':True,'id':sid}

    @app.delete('/api/flowpass/businesses/{bid}/finance/services/{sid}')
    def service_disable(bid:str,sid:str,request:Request):
        user=auth(request,bid,True)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            old=con.execute('SELECT * FROM fp_services WHERE id=? AND business_id=? AND enabled=1',(sid,bid)).fetchone()
            if not old:raise HTTPException(404,'Servicio inexistente o ya desactivado')
            ensure_service_not_in_use(con,bid,sid,old['name'])
            con.execute('UPDATE fp_services SET enabled=0 WHERE id=? AND business_id=?',(sid,bid))
            update_queue_catalog(con,bid,old['name'],None)
            audit(con,bid,user['id'],'flowpass_service_disabled',{'service_id':sid,'name':old['name']})
        # Retain historical sale and appointment snapshots. No DELETE on fp_sales.
        return {'ok':True,'id':sid,'disabled':True}

    @app.post('/api/flowpass/businesses/{bid}/finance/shift/open')
    def shift_open(bid:str,body:ShiftOpen,request:Request):
        user=auth(request,bid)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            if open_shift(con,bid):raise HTTPException(409,'La caja FlowPass ya está abierta')
            sid=str(uuid4())
            con.execute('INSERT INTO fp_shifts(id,business_id,actor_id,opening_cents,opened_at) VALUES(?,?,?,?,?)',(sid,bid,user['id'],body.opening_cents,now()))
            audit(con,bid,user['id'],'flowpass_shift_open',{'opening_cents':body.opening_cents})
        return {'id':sid}

    @app.post('/api/flowpass/businesses/{bid}/finance/shift/movement')
    def shift_movement(bid:str,body:ShiftMovement,request:Request):
        user=auth(request,bid)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE');shift=open_shift(con,bid)
            if not shift:raise HTTPException(409,'Primero abre caja FlowPass')
            if body.kind=='out' and expected(con,shift)<body.amount_cents:
                raise HTTPException(409,'Efectivo insuficiente')
            con.execute('INSERT INTO fp_cash_movements VALUES(?,?,?,?,?,?,?,?)',(str(uuid4()),bid,shift['id'],user['id'],body.kind,body.amount_cents,body.note.strip(),now()))
            audit(con,bid,user['id'],'flowpass_cash_movement',{'kind':body.kind,'amount_cents':body.amount_cents})
        return {'ok':True}

    @app.post('/api/flowpass/businesses/{bid}/finance/charges',status_code=201)
    def charge(bid:str,body:Charge,request:Request):
        user=auth(request,bid)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE');shift=open_shift(con,bid)
            if not shift:raise HTTPException(409,'Abre la caja FlowPass antes de cobrar')
            existing=con.execute('SELECT * FROM fp_sales WHERE business_id=? AND client_key=?',(bid,body.client_key)).fetchone()
            if existing:return {'sale':sale_view(existing),'duplicate':True}
            available={s['id']:s for s in services(con,bid)}
            svc=available.get(body.service_id)
            if not svc:raise HTTPException(404,'Servicio no disponible')
            extra_ids=body.extra_service_ids
            if len(set(extra_ids))!=len(extra_ids) or body.service_id in extra_ids:
                raise HTTPException(422,'Los servicios no pueden repetirse en una venta')
            if any(sid not in available for sid in extra_ids):
                raise HTTPException(404,'Servicio adicional no disponible')
            bill=[svc]+[available[sid] for sid in extra_ids]
            if any(s['price_cents']<=0 for s in bill):
                raise HTTPException(409,'El dueño debe definir el precio de cada servicio antes de cobrar')
            subtotal=sum(s['price_cents'] for s in bill)
            if body.discount_cents>=subtotal:
                raise HTTPException(422,'El descuento debe ser inferior al subtotal')
            if body.tip_cents>subtotal:
                raise HTTPException(422,'La propina supera el límite permitido')
            amount=subtotal-body.discount_cents+body.tip_cents
            if amount>100000000:raise HTTPException(422,'Total fuera de rango')
            if body.method=='cash' and (body.received_cents is None or body.received_cents<amount):
                raise HTTPException(422,'Efectivo recibido insuficiente')
            professional=None;rate_bps=0;commission_cents=0
            if body.professional_id:
                professional=con.execute('SELECT id,name FROM fp_professionals WHERE id=? AND business_id=? AND active=1',(body.professional_id,bid)).fetchone()
                if not professional:raise HTTPException(404,'Profesional no disponible en este negocio')
                rule=con.execute('SELECT rate_bps FROM fp_commission_rules WHERE business_id=? AND professional_id=?',(bid,body.professional_id)).fetchone()
                rate_bps=rule['rate_bps'] if rule else 0
                # Round half-up in integer cents. No commission on tips.
                commission_cents=((subtotal-body.discount_cents)*rate_bps+5000)//10000
            customer_record=None
            if body.customer_id:
                customer_record=con.execute('SELECT * FROM fp_customers WHERE id=? AND business_id=?',(body.customer_id,bid)).fetchone()
                if not customer_record:raise HTTPException(404,'Cliente no registrado en este negocio')
            if body.ticket_id:
                ticket=con.execute('SELECT * FROM flowpass_tickets WHERE id=? AND business_id=?',(body.ticket_id,bid)).fetchone()
                if not ticket:raise HTTPException(404,'Turno inexistente')
                if ticket['status'] not in ('serving','done'):raise HTTPException(409,'Inicia la atención antes de cobrar el turno')
                if ticket['service'].casefold()!=svc['name'].casefold():raise HTTPException(409,'El servicio elegido no coincide con el turno. Corrige la configuración antes de cobrar.')
                if con.execute("SELECT 1 FROM fp_sales WHERE ticket_id=? AND business_id=? AND status='paid'",(body.ticket_id,bid)).fetchone():
                    raise HTTPException(409,'Este turno ya tiene un cobro')
            if body.ticket_id and customer_record and ticket['name'] and customer_record['name'].casefold()!=ticket['name'].strip().casefold():
                raise HTTPException(409,'El nombre del cliente guardado no coincide con el del turno')
            sale_id=str(uuid4())
            con.execute('''INSERT INTO fp_sales(id,business_id,shift_id,service_id,service_name,amount_cents,customer,ticket_id,method,received_cents,status,client_key,created_at,actor_id,subtotal_cents,discount_cents,tip_cents,customer_id,professional_id,professional_name,commission_rate_bps,commission_cents)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(sale_id,bid,shift['id'],svc['id'],' + '.join(s['name'] for s in bill),amount,(ticket['name'] if body.ticket_id and ticket['name'] else customer_record['name'] if customer_record else body.customer.strip()),body.ticket_id,body.method,body.received_cents if body.method=='cash' else None,'paid',body.client_key,now(),user['id'],subtotal,body.discount_cents,body.tip_cents,body.customer_id,body.professional_id,professional['name'] if professional else None,rate_bps,commission_cents))
            con.executemany('INSERT INTO fp_sale_items(sale_id,service_id,service_name,price_cents,position) VALUES(?,?,?,?,?)',
                [(sale_id,s['id'],s['name'],s['price_cents'],pos) for pos,s in enumerate(bill)])
            if body.ticket_id and ticket['status']=='serving':
                con.execute("UPDATE flowpass_tickets SET status='done',updated_at=? WHERE id=? AND business_id=? AND status='serving'",(now(),body.ticket_id,bid))
            audit(con,bid,user['id'],'flowpass_charge',{'sale_id':sale_id,'service':svc['name'],'amount_cents':amount,'subtotal_cents':subtotal,'discount_cents':body.discount_cents,'tip_cents':body.tip_cents,'method':body.method})
            return {'sale':{**sale_view(con.execute('SELECT * FROM fp_sales WHERE id=?',(sale_id,)).fetchone()),'items':[{'service_id':s['id'],'service_name':s['name'],'price_cents':s['price_cents']} for s in bill]},'duplicate':False}

    @app.post('/api/flowpass/businesses/{bid}/finance/sales/{sale_id}/refund')
    def refund(bid:str,sale_id:str,body:Refund,request:Request):
        user=auth(request,bid,True)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            sale=con.execute('SELECT * FROM fp_sales WHERE business_id=? AND id=?',(bid,sale_id)).fetchone()
            if not sale:raise HTTPException(404,'Venta inexistente')
            if sale['status']!='paid':raise HTTPException(409,'Esta venta ya fue reembolsada')
            shift=open_shift(con,bid)
            if not shift:raise HTTPException(409,'Abre caja FlowPass para la devolución')
            if sale['method']=='cash' and expected(con,shift)<sale['amount_cents']:
                raise HTTPException(409,'Efectivo insuficiente')
            con.execute('UPDATE fp_sales SET status=?,refunded_at=?,refund_shift_id=?,refund_reason=? WHERE id=? AND business_id=?',('refunded',now(),shift['id'],body.reason.strip(),sale_id,bid))
            audit(con,bid,user['id'],'flowpass_refund',{'sale_id':sale_id,'amount_cents':sale['amount_cents'],'method':sale['method']})
        return {'ok':True}

    @app.post('/api/flowpass/businesses/{bid}/finance/shift/close')
    def shift_close(bid:str,body:ShiftClose,request:Request):
        user=auth(request,bid)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE');shift=open_shift(con,bid)
            if not shift:raise HTTPException(409,'No hay caja FlowPass abierta')
            exp=expected(con,shift)
            con.execute('UPDATE fp_shifts SET closed_at=?,counted_cents=? WHERE id=? AND business_id=?',(now(),body.counted_cents,shift['id'],bid))
            audit(con,bid,user['id'],'flowpass_shift_close',{'expected_cents':exp,'counted_cents':body.counted_cents,'difference_cents':body.counted_cents-exp})
            breakdown=shift_breakdown(con,con.execute('SELECT * FROM fp_shifts WHERE id=? AND business_id=?',(shift['id'],bid)).fetchone())
        return {'expected_cents':exp,'difference_cents':body.counted_cents-exp,'breakdown':breakdown}
