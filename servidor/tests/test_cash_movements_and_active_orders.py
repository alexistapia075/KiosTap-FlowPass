"""Regression: retry-safe cash ledger, concurrent withdrawals and active orders."""
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

TEMP = tempfile.TemporaryDirectory(prefix='kiostap-cash-review-')
os.environ.update(MESA_DATA_DIR=TEMP.name, MESA_PRODUCTION='0',
                  MESA_ENABLE_DAILY_BACKUPS='0', MESA_LEGACY_BEARER_AUTH='1')
import server
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def ledger():
    bid, uid, token = server.tid(), server.tid(), server.tid()
    with server.connection() as con:
        con.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',
                    (bid,bid,'Test',server.now()))
        con.execute('INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)',
                    (uid,uid+'@example.invalid','Test','unused'))
        con.execute('INSERT INTO memberships(business_id,user_id,role) VALUES(?,?,?)',(bid,uid,'owner'))
        con.execute('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES(?,?,?)',
                    (server.digest(token),uid,int(time.time())+3600))
    with TestClient(server.app) as c:
        base='/api/businesses/'+bid
        headers={'Authorization':'Bearer '+token}
        def req(method,path,data=None):
            return c.request(method,base+path,headers=headers,json=data)
        assert req('POST','/shift/open',{'opening_cents':10000}).status_code==200
        shift=req('GET','/shift').json()['shift']['id']
        yield bid,req,shift


def movement(shift,amount=1000,kind='out',key=None):
    return dict(shift_id=shift,client_key=key or server.tid(),kind=kind,
                amount_cents=amount,note='Movimiento de prueba')


@pytest.mark.parametrize('kind',['in','out'])
def test_retries_are_one_movement_even_concurrently(ledger,kind):
    bid,req,shift=ledger
    data=movement(shift,kind=kind)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:req('POST','/shift/movement',data),range(4)))
    assert [r.status_code for r in results]==[200]*4
    assert len({r.json()['event_id'] for r in results})==1
    current=req('GET','/shift').json()['shift']
    assert len(current['events'])==1
    assert current['expected_cents']==(11000 if kind=='in' else 9000)
    with server.connection() as con:
        assert con.execute("SELECT count(*) FROM audit WHERE business_id=? AND action='cash_movement'",(bid,)).fetchone()[0]==1


def test_insufficient_cash_and_concurrent_distinct_withdrawals(ledger):
    _,req,shift=ledger
    assert req('POST','/shift/movement',movement(shift,10001)).status_code==409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:req('POST','/shift/movement',movement(shift,7000)),range(2)))
    assert sorted(r.status_code for r in results)==[200,409]
    assert req('GET','/shift').json()['shift']['expected_cents']==3000


def test_key_reuse_with_changed_content_rejected(ledger):
    _,req,shift=ledger
    data=movement(shift)
    first=req('POST','/shift/movement',data)
    assert first.status_code==200
    for changes in ({'amount_cents':2000},{'kind':'in'},{'note':'Otro motivo'},{'shift_id':'other'}):
        assert req('POST','/shift/movement',{**data,**changes}).status_code==409
    assert req('GET','/shift').json()['shift']['expected_cents']==9000


def test_recovery_after_close_and_new_shift_does_not_write_new_shift(ledger):
    _,req,shift=ledger
    data=movement(shift)
    first=req('POST','/shift/movement',data).json()
    assert req('POST','/shift/close',{'counted_cents':9000}).status_code==200
    assert req('POST','/shift/movement',data).json()==first
    assert req('POST','/shift/open',{'opening_cents':5000}).status_code==200
    assert req('POST','/shift/movement',data).json()==first
    assert req('POST','/shift/movement',movement(shift)).status_code==409
    current=req('GET','/shift').json()['shift']
    assert current['expected_cents']==5000 and current['events']==[]


def test_missing_retry_information_and_invalid_amounts_fail_closed(ledger):
    _,req,shift=ledger
    data=movement(shift)
    for field in ('client_key','shift_id'):
        invalid={k:v for k,v in data.items() if k!=field}
        assert req('POST','/shift/movement',invalid).status_code==428
    for amount in (True,1.2,0,-1):
        assert req('POST','/shift/movement',{**data,'amount_cents':amount}).status_code==422
    assert req('POST','/shift/movement',{**data,'note':'   '}).status_code==422
    assert req('GET','/shift').json()['shift']['events']==[]


def test_key_is_business_scoped(ledger):
    bid,req,shift=ledger
    data=movement(shift)
    assert req('POST','/shift/movement',data).status_code==200
    with server.connection() as con:
        assert con.execute('SELECT business_id FROM cash_movement_requests WHERE client_key=?',(data['client_key'],)).fetchone()[0]==bid
    # A guessed foreign shift is not accepted even with a new key.
    assert req('POST','/shift/movement',movement('foreign-shift')).status_code==409


def test_active_orders_survive_recent_history_window(ledger):
    bid,req,_=ledger
    active=[]
    with server.connection() as con:
        for i,status in enumerate(['pending','paid','ready','delivered','paid']+['delivered']*250):
            oid=server.tid()
            if i<3:active.append(oid)
            stamp=('2020-01-01T00:00:00+00:00' if i<5 else server.now())
            con.execute('''INSERT INTO orders(id,business_id,folio,business_day,status,items,total_cents,created_at,updated_at,table_id,refunded_at)
                VALUES(?,?,?,?,?,'[]',100,?,?,?,?)''',
                (oid,bid,i+1,'2026-11-14',status,stamp,stamp,'test-table' if i==0 else None,stamp if i==4 else None))
        # Neighbor tenant must not leak through the history subquery.
        other=server.tid()
        con.execute('INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)',(other,other,'Other',server.now()))
        con.execute("INSERT INTO orders(id,business_id,folio,business_day,status,items,total_cents,created_at,updated_at) VALUES(?,?,1,'2026-11-14','paid','[]',100,?,?)",('foreign-order',other,server.now(),server.now()))
    orders=req('GET','/orders').json()['orders']
    assert len(orders)==253
    assert set(active)<=set(o['id'] for o in orders)
    assert len({o['id'] for o in orders})==253
    assert all(o['business_id']==bid for o in orders)


def test_simultaneous_open_shift_returns_conflict_not_server_error(ledger):
    _,req,_=ledger
    assert req('POST','/shift/close',{'counted_cents':10000}).status_code==200
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:req('POST','/shift/open',{'opening_cents':0}),range(2)))
    assert sorted(r.status_code for r in results)==[200,409]


def test_close_and_withdrawal_are_serialized(ledger):
    bid,req,shift=ledger
    with ThreadPoolExecutor(max_workers=2) as pool:
        cash=pool.submit(req,'POST','/shift/movement',movement(shift,1000))
        close=pool.submit(req,'POST','/shift/close',{'counted_cents':9000})
        cash,close=cash.result(),close.result()
    assert close.status_code==200
    assert cash.status_code in (200,409)
    assert close.json()['expected_cents']==(9000 if cash.status_code==200 else 10000)
