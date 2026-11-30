"""V58 dashboard verification: real ledger totals, tenant isolation and no fake profit."""
import sqlite3
from contextlib import contextmanager
from zoneinfo import ZoneInfo
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from finance_insights_v58 import attach


def fixture(tmp_path):
    db=tmp_path/'insights.sqlite'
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
        CREATE TABLE users(id TEXT PRIMARY KEY,display_name TEXT);
        INSERT INTO users VALUES('u1','María');
        INSERT INTO users VALUES('u2','Cajero');
        CREATE TABLE kt_manual_entries(business_id TEXT,kind TEXT,amount_cents INTEGER,
            created_at TEXT,actor_id TEXT);
        CREATE TABLE restaurant_payments(business_id TEXT,order_id TEXT,
            amount_cents INTEGER,tip_cents INTEGER,created_at TEXT);
        CREATE INDEX ix_tenders_business ON restaurant_payments(business_id,order_id);
        CREATE TABLE restaurant_refunds(business_id TEXT,amount_cents INTEGER,
            tip_cents INTEGER,created_at TEXT);
        CREATE TABLE orders(id TEXT,business_id TEXT,total_cents INTEGER,paid_at TEXT,
            refunded_at TEXT,status TEXT,refund_total_cents INTEGER,
            service_managed INTEGER DEFAULT 0,settled_cents INTEGER DEFAULT 0);
        CREATE TABLE audit(business_id TEXT,actor_id TEXT,action TEXT,
            details TEXT,created_at TEXT);
        CREATE TABLE inventory_order_costs(business_id TEXT,order_id TEXT,
            estimated_cost_cents INTEGER,complete INTEGER,captured_at TEXT);
        """)
        con.executemany("INSERT INTO kt_manual_entries VALUES(?,?,?,?,?)",[
          ('biz','sale',2500,'2026-11-18T03:00:00+00:00','u1'),
          ('biz','expense',500,'2026-11-18T03:03:00+00:00','u1'),
          ('biz','sale',4000,'2026-11-09T18:00:00+00:00','u1'),
          ('other','sale',900000,'2026-11-17T18:00:00+00:00','u2')])
        con.executemany("INSERT INTO orders(id,business_id,total_cents,paid_at,refunded_at,status,refund_total_cents) VALUES(?,?,?,?,?,?,?)",[
          ('legacy','biz',6000,'2026-11-17T18:00:00+00:00','2026-11-18T18:00:00+00:00','paid',0),
          ('stable','biz',3200,'2026-11-17T20:00:00+00:00',None,'paid',0),
          ('partial','biz',7000,None,None,'pending',0),
          ('unpaid','biz',2500,None,None,'pending',0),
          ('partial-service','biz',4000,'2026-11-17T20:00:00+00:00',None,'pending',0),
          ('other-legacy','other',600000,'2026-11-17T18:00:00+00:00',None,'paid',0)])
        con.execute("UPDATE orders SET service_managed=1,settled_cents=1000 WHERE id='partial-service'")
        con.execute("UPDATE orders SET service_managed=1 WHERE id='unpaid'")
        con.executemany("INSERT INTO restaurant_payments VALUES(?,?,?,?,?)",[
          ('biz','partial',2000,300,'2026-11-17T20:00:00+00:00'),
          ('other','other-legacy',600000,0,'2026-11-17T20:00:00+00:00')])
        con.execute("INSERT INTO restaurant_refunds VALUES(?,?,?,?)",
          ('biz',500,100,'2026-11-18T18:00:00+00:00'))
        con.executemany("INSERT INTO audit VALUES(?,?,?,?,?)",[
          ('biz','u1','order_created','{}','2026-11-17T18:00:00+00:00'),
          ('biz','u1','restaurant_payment','{}','2026-11-17T20:00:00+00:00'),
          ('biz','u2','kitchen_stage','{}','2026-11-18T16:00:00+00:00'),
          ('biz','u1','manual_sale','{}','2026-11-09T18:00:00+00:00'),
          ('other','u2','restaurant_payment','{}','2026-11-17T20:00:00+00:00')])
        con.executemany("INSERT INTO inventory_order_costs VALUES(?,?,?,?,?)",[
          ('biz','legacy',1300,1,'2026-11-17T18:05:00+00:00'),
          ('biz','stable',1100,1,'2026-11-17T20:05:00+00:00'),
          ('biz','partial',None,0,'2026-11-17T20:30:00+00:00'),
          ('biz','unpaid',700,1,'2026-11-17T20:31:00+00:00'),
          ('biz','partial-service',900,1,'2026-11-17T20:32:00+00:00'),
          ('other','other-legacy',1000,1,'2026-11-17T20:30:00+00:00')])
    app=FastAPI()
    def auth(req,bid,roles):
        if req.headers.get('X-Role','owner') not in roles:raise HTTPException(403,'No autorizado')
        if bid!='biz':raise HTTPException(403,'Negocio no autorizado')
        return {'id':'u1'},{'role':'owner'}
    attach(app,connection,auth,ZoneInfo('America/Mexico_City'))
    return TestClient(app)


def test_insights_financial_parity_comparison_and_hourly(tmp_path):
    c=fixture(tmp_path)
    resp=c.get('/api/businesses/biz/finance/insights',params={'days':7,'until':'2026-11-18'})
    assert resp.status_code==200,resp.text
    d=resp.json()
    assert d['from']=='2026-11-12' and d['until']=='2026-11-18'
    assert d['previous_from']=='2026-11-05' and d['previous_until']=='2026-11-11'
    assert d['current']['gross_cents']==13700
    assert d['current']['refunded_cents']==6500
    assert d['current']['net_sales_cents']==7200
    assert d['current']['expenses_cents']==500
    assert d['current']['cashflow_after_expenses_cents']==6700
    assert d['current']['tips_cents']==300
    assert d['current']['refunded_tips_cents']==100
    assert d['current']['collection_count']==4 and d['current']['quick_sale_count']==1
    assert d['previous']['gross_cents']==4000
    assert d['previous']['net_sales_cents']==4000
    assert d['changes_pct']['net_sales_cents']==80
    assert d['changes_pct']['expenses_cents'] is None
    hours={x['hour']:x for x in d['hourly']}
    assert len(hours)==24
    assert hours[12]['gross_cents']==6000
    assert hours[14]['gross_cents']==5200
    assert hours[21]['gross_cents']==2500
    assert sum(x['gross_cents'] for x in d['hourly'])==d['current']['gross_cents']
    assert sum(x['gross_cents'] for x in d['weekdays'])==d['current']['gross_cents']
    assert sum(x['days'] for x in d['weekdays'])==7


def test_insights_staff_costs_and_access(tmp_path):
    c=fixture(tmp_path)
    d=c.get('/api/businesses/biz/finance/insights',
            params={'days':30,'until':'2026-11-18'}).json()
    staff={x['display_name']:x for x in d['staff_activity']}
    assert staff['María']['order_created']==1
    assert staff['María']['restaurant_payment']==1
    assert staff['Cajero']['kitchen_stage']==1
    assert staff['Cajero']['restaurant_payment']==0
    cost=d['cost_coverage']
    assert cost['orders_with_snapshot']==5
    assert cost['orders_with_complete_cost']==4
    assert cost['orders_without_complete_cost']==1
    assert cost['eligible_orders']==1
    assert cost['known_ingredient_cost_cents']==1100
    assert cost['estimated_contribution_cents']==2100
    assert c.get('/api/businesses/biz/finance/insights',
                 headers={'X-Role':'cashier'}).status_code==403
    assert c.get('/api/businesses/other/finance/insights').status_code==403


@pytest.mark.parametrize('days', [0,-1,1,31,91,365])
def test_insights_rejects_unsupported_periods(tmp_path,days):
    c=fixture(tmp_path)
    assert c.get('/api/businesses/biz/finance/insights',
                 params={'days':days}).status_code==422


def test_insights_no_movements_and_bad_dates(tmp_path):
    c=fixture(tmp_path)
    d=c.get('/api/businesses/biz/finance/insights',
            params={'days':90,'until':'2026-08-01'}).json()
    assert d['current']['gross_cents']==0
    assert d['current']['collection_count']==0
    assert not d['staff_activity']
    assert d['cost_coverage']['eligible_orders']==0
    for bad in ['18-11-2026','2026-13-01','today']:
        assert c.get('/api/businesses/biz/finance/insights',
            params={'until':bad}).status_code==422


def test_ticket_average_counts_completed_orders_not_partial_payment_rows(tmp_path):
    c=fixture(tmp_path)
    db=tmp_path/'insights.sqlite'
    with sqlite3.connect(db) as con:
        con.execute("""INSERT INTO orders
            (id,business_id,total_cents,paid_at,refunded_at,status,refund_total_cents)
            VALUES(?,?,?,?,?,?,?)""",
            ('split-paid','biz',5000,'2026-11-17T21:00:00+00:00',None,'paid',0))
        con.executemany("INSERT INTO restaurant_payments VALUES(?,?,?,?,?)",[
            ('biz','split-paid',2000,0,'2026-11-17T19:00:00+00:00'),
            ('biz','split-paid',3000,0,'2026-11-17T21:00:00+00:00')])
    d=c.get('/api/businesses/biz/finance/insights',
            params={'days':7,'until':'2026-11-18'}).json()
    # Fully refunded legacy order is excluded; stable + split-payment order remain.
    assert d['current']['paid_order_count']==2
    assert d['current']['order_value_cents']==8200
    assert d['current']['average_order_ticket_cents']==4100
    assert d['current']['collection_count']==6
    hours={x['hour']:x for x in d['hourly']}
    assert hours[15]['paid_order_count']==1
    assert hours[15]['order_value_cents']==5000
