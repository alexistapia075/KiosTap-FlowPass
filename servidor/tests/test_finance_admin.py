"""Regression tests for quick financial entries and payment settings."""
import hashlib
import sqlite3
from contextlib import contextmanager
from datetime import timezone
from zoneinfo import ZoneInfo
from fastapi import FastAPI
from fastapi.testclient import TestClient
from finance_admin import schema, attach

def make_client(tmp_path,business_timezone=timezone.utc):
    db=tmp_path/'test.sqlite'
    @contextmanager
    def connection():
        con=sqlite3.connect(db)
        con.row_factory=sqlite3.Row
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()
    with connection() as con:
        con.executescript("""
        CREATE TABLE businesses(id TEXT PRIMARY KEY,qr_mode TEXT DEFAULT 'pay_first');
        INSERT INTO businesses(id,qr_mode) VALUES('biz','pay_first');
        CREATE TABLE shifts(id TEXT PRIMARY KEY,business_id TEXT,opened_by TEXT,opening_cents INTEGER,opened_at TEXT,closed_at TEXT,closing_cents INTEGER);
        CREATE TABLE cash_events(id TEXT,shift_id TEXT,business_id TEXT,actor_id TEXT,kind TEXT,amount_cents INTEGER,note TEXT,created_at TEXT,order_id TEXT);
        CREATE TABLE restaurant_payments(id TEXT,order_id TEXT,business_id TEXT,method TEXT,amount_cents INTEGER,tip_cents INTEGER DEFAULT 0,created_at TEXT);
        CREATE TABLE restaurant_refunds(payment_id TEXT,business_id TEXT,amount_cents INTEGER,tip_cents INTEGER DEFAULT 0,created_at TEXT);
        CREATE TABLE orders(id TEXT,business_id TEXT,total_cents INTEGER,paid_at TEXT,refunded_at TEXT,items TEXT,status TEXT);
        CREATE TABLE products(name TEXT,business_id TEXT);
        INSERT INTO shifts VALUES('shift1','biz','owner',20000,'2026-11-17T14:00:00+00:00',NULL,NULL);
        """)
        schema(con)
    app=FastAPI()
    def auth(req,bid,roles=None):
        assert bid=='biz'
        return {'id':'owner'},{'role':'owner'}
    def audit(con,bid,actor,action,detail):
        pass
    attach(app,connection,auth,audit,lambda:'2026-11-17T16:00:00+00:00',business_timezone,b'secret')
    return TestClient(app),connection

def test_manual_sale_is_idempotent_and_cash_only_affects_till(tmp_path):
    client,connection=make_client(tmp_path)
    base={'amount_cents':3500,'concept':'Venta general','method':'cash','shift_id':'shift1','client_key':'unique-key-00001'}
    assert client.post('/api/businesses/biz/finance/sale',json=base).status_code==201
    repeated=client.post('/api/businesses/biz/finance/sale',json=base)
    assert repeated.status_code==201 and repeated.json()['replayed']
    verified=client.get('/api/businesses/biz/finance/entry/by-client-key/unique-key-00001').json()
    assert verified['found'] is True and verified['entry']['amount_cents']==3500
    assert client.get('/api/businesses/biz/finance/entry/by-client-key/unknown-key-00001').json()['found'] is False
    with connection() as con:
        assert con.execute('SELECT count(*) FROM kt_manual_entries').fetchone()[0]==1
        assert con.execute("SELECT sum(amount_cents) FROM cash_events WHERE kind='sale'").fetchone()[0]==3500
    today=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    assert today['gross_cents']==3500 and today['net_sales_cents']==3500
    assert today['profit_cents'] is None
    assert client.post('/api/businesses/biz/finance/sale',json={**base,'amount_cents':4000}).status_code==409

def test_cash_expense_checks_balance_and_non_cash_does_not_change_till(tmp_path):
    client,connection=make_client(tmp_path)
    out={'amount_cents':5000,'concept':'Compra insumos','method':'cash','shift_id':'shift1','client_key':'expense-key-00001'}
    assert client.post('/api/businesses/biz/finance/expense',json=out).status_code==201
    assert client.post('/api/businesses/biz/finance/expense',json={**out,'client_key':'expense-key-00002','amount_cents':16000}).status_code==409
    assert client.post('/api/businesses/biz/finance/expense',json={**out,'client_key':'expense-key-00003','method':'transfer'}).status_code==201
    with connection() as con:
        assert con.execute("SELECT count(*) FROM cash_events WHERE kind='out'").fetchone()[0]==1
    result=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    assert result['expenses_cents']==10000

def test_settings_restrict_modes_and_require_active_shift(tmp_path):
    client,connection=make_client(tmp_path)
    assert client.get('/api/businesses/biz/finance/settings').json()['payment_mode']=='before'
    assert client.put('/api/businesses/biz/finance/settings',json={'payment_mode':'flexible'}).status_code==200
    assert client.get('/api/businesses/biz/finance/settings').json()['payment_mode']=='flexible'
    assert client.put('/api/businesses/biz/finance/settings',json={'payment_mode':'unsupported'}).status_code==422
    with connection() as con:
        con.execute("UPDATE shifts SET closed_at='2026-11-17T18:00:00+00:00'")
    sale={'amount_cents':100,'concept':'Venta rápida','method':'cash','shift_id':'shift1','client_key':'another-key-00001'}
    assert client.post('/api/businesses/biz/finance/sale',json=sale).status_code==409

def test_daily_methods_and_partial_payment_do_not_double_count(tmp_path):
    client,connection=make_client(tmp_path)
    with connection() as con:
        con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)",
                    ('classic','biz',4000,'2026-11-17T12:00:00+00:00',None,'[]','paid'))
        con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)",
                    ('partial','biz',12000,None,None,'[]','pending'))
        con.execute("INSERT INTO restaurant_payments(id,order_id,business_id,method,amount_cents,created_at) VALUES(?,?,?,?,?,?)",
                    ('payment1','partial','biz','card',3000,'2026-11-17T13:00:00+00:00'))
        con.execute("INSERT INTO restaurant_refunds(payment_id,business_id,amount_cents,created_at) VALUES(?,?,?,?)",
                    ('payment1','biz',1000,'2026-11-17T14:00:00+00:00'))
    quick={'amount_cents':2000,'concept':'Venta sin menú','method':'transfer',
           'shift_id':'shift1','client_key':'transfer-key-00001'}
    assert client.post('/api/businesses/biz/finance/sale',json=quick).status_code==201
    today=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    methods={x['method']:x for x in today['by_method']}
    assert today['gross_cents']==9000
    assert today['refunded_cents']==1000
    assert today['net_sales_cents']==8000
    assert methods['cash']['net_cents']==4000
    assert methods['card']['net_cents']==2000
    assert methods['transfer']['net_cents']==2000
    assert client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-16'}).json()['gross_cents']==0


def test_cash_reconciliation_uses_full_shift_events_and_actual_close(tmp_path):
    client,connection=make_client(tmp_path)
    sale={'amount_cents':4500,'concept':'Venta en efectivo','method':'cash',
          'shift_id':'shift1','client_key':'cash-recon-sale-01'}
    expense={'amount_cents':1500,'concept':'Compra de insumos','method':'cash',
             'shift_id':'shift1','client_key':'cash-recon-exp-001'}
    assert client.post('/api/businesses/biz/finance/sale',json=sale).status_code==201
    assert client.post('/api/businesses/biz/finance/expense',json=expense).status_code==201
    result=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    cash=result['cash_reconciliation']
    assert cash['opening_cents']==20000
    assert cash['expected_cents']==23000
    assert cash['counted_cents'] is None
    assert cash['difference_cents'] is None
    with connection() as con:
        con.execute("UPDATE shifts SET closing_cents=22900,closed_at='2026-11-17T20:00:00+00:00' WHERE id='shift1'")
    closed=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()['cash_reconciliation']
    assert closed['expected_cents']==23000
    assert closed['counted_cents']==22900
    assert closed['difference_cents']==-100
    previous=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-16'}).json()
    assert previous['cash_reconciliation'] is None
    with connection() as con:
        con.execute("INSERT INTO shifts VALUES(?,?,?,?,?,?,?)",
                    ('shift2','biz','owner',5000,'2026-11-18T08:00:00+00:00',None,None))
    report=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    assert report['cash_reconciliation']['shift_id']=='shift1'
    assert report['cash_reconciliation']['difference_cents']==-100
    with connection() as con:
        con.execute("INSERT INTO shifts VALUES(?,?,?,?,?,?,?)",
                    ('shift3','biz','owner',10000,'2026-11-17T21:00:00+00:00','2026-11-17T23:00:00+00:00',10150))
        con.execute("INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)",
                    ('shift3-sale','shift3','biz','owner','sale',200,'Late sale','2026-11-17T22:00:00+00:00',None))
    multi=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    all_shifts={sh['shift_id']:sh for sh in multi['cash_reconciliations']}
    assert set(all_shifts)=={'shift1','shift3'}
    assert all_shifts['shift1']['difference_cents']==-100
    assert all_shifts['shift3']['difference_cents']==-50
    assert 'shift2' not in all_shifts

def test_tips_are_separate_from_sales_and_cash_expected_includes_tips(tmp_path):
    client,connection=make_client(tmp_path)
    with connection() as con:
        con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)",
                    ('tip-order','biz',4000,'2026-11-17T12:00:00+00:00',None,'[]','paid'))
        con.execute("INSERT INTO restaurant_payments(id,order_id,business_id,method,amount_cents,tip_cents,created_at) VALUES(?,?,?,?,?,?,?)",
                    ('tip-pay','tip-order','biz','cash',4000,500,'2026-11-17T12:00:00+00:00'))
        con.execute("INSERT INTO restaurant_refunds(payment_id,business_id,amount_cents,tip_cents,created_at) VALUES(?,?,?,?,?)",
                    ('tip-pay','biz',1000,200,'2026-11-17T15:00:00+00:00'))
        con.execute("INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)",
                    ('cash-sale','shift1','biz','owner','sale',4000,'sale','2026-11-17T12:00:00+00:00','tip-order'))
        con.execute("INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)",
                    ('cash-tip','shift1','biz','owner','in',500,'tip','2026-11-17T12:00:00+00:00','tip-order'))
        con.execute("INSERT INTO cash_events VALUES(?,?,?,?,?,?,?,?,?)",
                    ('cash-refund','shift1','biz','owner','refund',1200,'return','2026-11-17T15:00:00+00:00',None))
    data=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    assert data['gross_cents']==4000
    assert data['refunded_cents']==1000
    assert data['net_sales_cents']==3000
    assert data['tips_cents']==500
    assert data['refunded_tips_cents']==200
    assert data['net_tips_cents']==300
    assert data['cash_reconciliation']['expected_cents']==23300
    method=next(m for m in data['by_method'] if m['method']=='cash')
    assert method['tips_cents']==500 and method['refunded_tips_cents']==200

def test_overnight_shift_is_counted_once_on_opening_business_day(tmp_path):
    client,connection=make_client(tmp_path)
    with connection() as con:
        con.execute("UPDATE shifts SET opened_at='2026-11-17T23:30:00+00:00',closed_at='2026-11-18T02:30:00+00:00',closing_cents=20000 WHERE id='shift1'")
    prior=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    next_day=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-18'}).json()
    assert [s['shift_id'] for s in prior['cash_reconciliations']]==['shift1']
    assert next_day['cash_reconciliations']==[]


def test_manual_entries_follow_business_timezone_not_utc_midnight(tmp_path):
    client,connection=make_client(tmp_path,ZoneInfo('America/Mexico_City'))
    with connection() as con:
        con.execute("""INSERT INTO kt_manual_entries
        (id,business_id,actor_id,kind,amount_cents,concept,method,shift_id,client_key,request_hash,created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        ('sale-local','biz','owner','sale',2500,'Venta nocturna','transfer','shift1',
         'local-night-sale-key', 'hash','2026-11-18T03:00:00+00:00'))
        con.execute("""INSERT INTO kt_manual_entries
        (id,business_id,actor_id,kind,amount_cents,concept,method,shift_id,client_key,request_hash,created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        ('sale-next','biz','owner','sale',1500,'Venta madrugada','transfer','shift1',
         'next-morning-key', 'hash','2026-11-18T08:00:00+00:00'))
    on_17=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    on_18=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-18'}).json()
    assert on_17['manual_sales_cents']==2500
    assert on_18['manual_sales_cents']==1500
    assert on_17['gross_cents']==2500 and on_18['gross_cents']==1500

def test_deferred_refunds_are_attributed_to_refund_day(tmp_path):
    client,connection=make_client(tmp_path)
    with connection() as con:
        con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)",
                    ('legacy-next-day','biz',8000,'2026-11-17T12:00:00+00:00',
                     '2026-11-18T14:00:00+00:00','[]','paid'))
        con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)",
                    ('service-next-day','biz',12000,'2026-11-17T12:00:00+00:00',
                     None,'[]','paid'))
        con.execute("""INSERT INTO restaurant_payments
                    (id,order_id,business_id,method,amount_cents,tip_cents,created_at)
                    VALUES(?,?,?,?,?,?,?)""",
                    ('refund-tender','service-next-day','biz','card',12000,0,
                     '2026-11-17T15:00:00+00:00'))
        con.execute("""INSERT INTO restaurant_refunds
                    (payment_id,business_id,amount_cents,tip_cents,created_at)
                    VALUES(?,?,?,?,?)""",
                    ('refund-tender','biz',4000,0,'2026-11-18T17:00:00+00:00'))
    prior=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-17'}).json()
    next_day=client.get('/api/businesses/biz/finance/summary',params={'day':'2026-11-18'}).json()
    assert prior['gross_cents']==20000 and prior['refunded_cents']==0
    assert next_day['gross_cents']==0 and next_day['refunded_cents']==12000
    assert next_day['net_sales_cents']==-12000
    assert next(x for x in next_day['by_method'] if x['method']=='card')['refunded_cents']==4000


def test_finance_trends_v56_match_daily_ledger_and_refund_date(tmp_path):
    client,connection=make_client(tmp_path,ZoneInfo('America/Mexico_City'))
    # 03:00 UTC on November 18 is still November 17 in this business.
    with connection() as con:
        con.execute("""INSERT INTO kt_manual_entries
            (id,business_id,actor_id,kind,amount_cents,concept,method,shift_id,client_key,request_hash,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            ('quick-trend','biz','owner','sale',2800,'Venta nocturna','cash','shift1',
             'trend-sale-00001','fingerprint','2026-11-18T03:00:00+00:00'))
        con.execute("""INSERT INTO kt_manual_entries
            (id,business_id,actor_id,kind,amount_cents,concept,method,shift_id,client_key,request_hash,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            ('expense-trend','biz','owner','expense',650,'Gasto nocturno','cash','shift1',
             'trend-exp-00001','fingerprint','2026-11-18T03:05:00+00:00'))
        con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)",
            ('legacy-trend','biz',4000,'2026-11-17T16:00:00+00:00',
             '2026-11-18T15:00:00+00:00','[]','paid'))
        con.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?)",
            ('partial-trend','biz',7000,None,None,'[]','pending'))
        con.execute("""INSERT INTO restaurant_payments
            (id,order_id,business_id,method,amount_cents,tip_cents,created_at)
            VALUES(?,?,?,?,?,?,?)""",
            ('partial-pay','partial-trend','biz','card',3000,120,
             '2026-11-17T18:00:00+00:00'))
        con.execute("""INSERT INTO restaurant_refunds
            (payment_id,business_id,amount_cents,tip_cents,created_at)
            VALUES(?,?,?,?,?)""",
            ('partial-pay','biz',900,0,'2026-11-18T15:05:00+00:00'))
    trend=client.get('/api/businesses/biz/finance/trends',
                    params={'days':7,'until':'2026-11-18'})
    assert trend.status_code==200,trend.text
    data=trend.json()
    assert data['days']==7 and len(data['series'])==7
    assert data['from']=='2026-11-12'
    by_date={row['date']:row for row in data['series']}
    assert by_date['2026-11-17']['gross_cents']==9800
    assert by_date['2026-11-17']['expenses_cents']==650
    assert by_date['2026-11-17']['net_sales_cents']==9800
    assert by_date['2026-11-18']['gross_cents']==0
    assert by_date['2026-11-18']['refunded_cents']==4900
    assert by_date['2026-11-18']['net_sales_cents']==-4900
    assert data['totals']['net_sales_cents']==4900
    for day in ('2026-11-17','2026-11-18'):
        summary=client.get('/api/businesses/biz/finance/summary',
                           params={'day':day}).json()
        for field in ('gross_cents','refunded_cents','net_sales_cents','expenses_cents',
                      'cashflow_after_expenses_cents'):
            assert by_date[day][field]==summary[field],(day,field,by_date[day],summary)
    assert client.get('/api/businesses/biz/finance/trends',
                      params={'days':30,'until':'2026-11-18'}).json()['days']==30
    assert client.get('/api/businesses/biz/finance/trends',
                      params={'days':366}).status_code==422
    assert client.get('/api/businesses/biz/finance/trends',
                      params={'until':'18-11-2026'}).status_code==422


def test_finance_trends_v56_empty_period_never_fabricates_sales(tmp_path):
    client,_=make_client(tmp_path)
    report=client.get('/api/businesses/biz/finance/trends',
                      params={'days':30,'until':'2026-09-20'})
    assert report.status_code==200,report.text
    data=report.json()
    assert len(data['series'])==30
    assert all(x['gross_cents']==0 and x['expenses_cents']==0 and x['net_sales_cents']==0
               for x in data['series'])
    assert all(v==0 for v in data['totals'].values())
