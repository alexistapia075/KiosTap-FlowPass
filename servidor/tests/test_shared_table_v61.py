"""V61 integration tests: two QR guests, tenant isolation, idempotent checkout.

Runs in a child process with its own SQLite DB; no production data is touched.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r'''
import os
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from server import app, connection

def ok(resp, code=200):
    assert resp.status_code == code, (resp.status_code, resp.text)
    return resp.json()

owner=TestClient(app)
registered=ok(owner.post('/api/register',json={
    'business_name':'Prueba Mesa','slug':'mesa-compartida',
    'name':'Owner','email':'table-owner@test.invalid',
    'password':'SecurePassword123!','template':'blank'
}),201)
token=registered['token']
bid=registered['business_id']
auth={'Authorization':'Bearer '+token}
table=ok(owner.post('/api/businesses/'+bid+'/tables',headers=auth,
    json={'name':'Mesa 3','seats':4}),201)['id']
product=ok(owner.post('/api/businesses/'+bid+'/products',headers=auth,
    json={'name':'Torta','category':'Comida','price_cents':1250}),201)['id']
one=TestClient(app)
two=TestClient(app)
base='/api/public/mesa-compartida/tables/'+table+'/shared'
assert ok(one.get('/api/public/mesa-compartida'))['business']['shared_tables_enabled']
assert one.get('/pedido-compartido/mesa-compartida?table='+table).status_code==200
# No physical table code: no one may read or edit this cart, even with its QR.
assert one.get(base).status_code==403
assert one.post(base+'/mutate',json={'action':'add','expected_revision':0,'product_id':product}).status_code==403
assert one.post(base+'/join',json={'code':'AAAAAAAAAAAA'}).status_code==403
assert one.post(base+'/join',json={'code':'AAAAAAAAAAAA'},headers={'Origin':'https://attacker.invalid'}).status_code==403
assert one.post('/api/businesses/'+bid+'/tables/'+table+'/shared-code/rotate',json={}).status_code in (401,403)
code=ok(owner.post('/api/businesses/'+bid+'/tables/'+table+'/shared-code/rotate',headers=auth,json={}))['code']
assert len(code)==12 and code not in str(one.get('/api/public/mesa-compartida').json())
assert one.post(base+'/join',json={'code':'AAAAAAAAAAAA'}).status_code==403
ok(one.post(base+'/join',json={'code':code}))
ok(two.post(base+'/join',json={'code':code}))
s1=ok(one.get(base))
s2=ok(two.get(base))
assert s1['session_id']==s2['session_id'] and s1['revision']==0
assert one.get(base).headers.get('cache-control')=='no-store, private'
with one:
    with one.websocket_connect(base+'/live') as events:
        assert events.receive_json()['type']=='connected'
        added=ok(one.post(base+'/mutate',json={
            'expected_revision':0,'action':'add','product_id':product,
            'quantity':2,'guest':'Primera persona','note':'Sin chile'
        }))
        assert events.receive_json()['type']=='cart_changed'
assert added['revision']==1 and added['total_cents']==2500
assert added['lines'][0]['guest']=='Primera persona'
assert ok(two.get(base))['lines'][0]['note']=='Sin chile'
assert two.post(base+'/mutate',json={
    'expected_revision':0,'action':'add','product_id':product
}).status_code==409
# A guest on a different table/business cannot read this group's cart.
other=ok(owner.post('/api/businesses/'+bid+'/tables',headers=auth,
    json={'name':'Mesa 4','seats':2}),201)['id']
assert one.get('/api/public/mesa-compartida/tables/'+other+'/shared').status_code==403
assert one.get('/api/public/mesa-compartida/tables/not-a-table/shared').status_code==422
r=two.post(base+'/mutate',json={
    'expected_revision':1,'action':'add','product_id':product,
    'quantity':1,'guest':'Segunda persona'
})
assert r.status_code==200,r.text
assert r.json()['revision']==2 and r.json()['total_cents']==3750
# Rotating the access code immediately invalidates both browsers' old cookies.
with one:
    with one.websocket_connect(base+'/live') as events:
        assert events.receive_json()['type']=='connected'
        new_code=ok(one.post('/api/businesses/'+bid+'/tables/'+table+'/shared-code/rotate',headers=auth,json={}))['code']
        assert events.receive_json()['type']=='access_revoked'
assert new_code!=code
assert one.get(base).status_code==403
assert two.get(base).status_code==403
assert one.post(base+'/join',json={'code':code}).status_code==403
ok(one.post(base+'/join',json={'code':new_code}))
ok(two.post(base+'/join',json={'code':new_code}))
fresh=ok(one.get(base))
assert fresh['total_cents']==0 and fresh['revision']==3
assert fresh['lines']==[] and fresh['session_id']!=s1['session_id']
assert ok(one.post(base+'/mutate',json={
    'expected_revision':3,'action':'add','product_id':product,
    'quantity':3,'guest':'Mesa nueva'
}))['total_cents']==3750
payload={'expected_revision':4,'customer':'Mesa nueva','payment_timing':'before'}
# Both tabs submit simultaneously: server must generate precisely one order.
with ThreadPoolExecutor(max_workers=2) as pool:
    outcomes=list(pool.map(lambda client:client.post(base+'/submit',json=payload),[one,two]))
assert all(x.status_code==200 for x in outcomes),[(x.status_code,x.text) for x in outcomes]
orders=[x.json()['order']['id'] for x in outcomes]
assert orders[0]==orders[1]
assert outcomes[0].json()['status']=='submitted'
assert one.post(base+'/mutate',json={
    'expected_revision':2,'action':'remove',
    'line_id':r.json()['lines'][0]['id']
}).status_code==409
with connection() as con:
    stored=con.execute('SELECT id,total_cents FROM orders WHERE business_id=?',(bid,)).fetchall()
assert len(stored)==1 and stored[0]['id']==orders[0] and stored[0]['total_cents']==3750
again=ok(two.post(base+'/submit',json=payload))
assert again['order']['id']==orders[0]
assert one.post(base+'/new',json={'expected_revision':1}).status_code==409
next_order=ok(one.post(base+'/new',json={'expected_revision':4}))
assert next_order['revision']==5 and next_order['status']=='open'
assert next_order['lines']==[] and next_order['session_id']!=s1['session_id']
assert one.get('/api/public/mesa-compartida/track/'+orders[0]+'?token='+outcomes[0].json()['order']['tracking_token']).status_code==200
# Dynamic feature flag disables public link and API.
os.environ['KIOSTAP_SHARED_TABLES']='0'
assert one.get(base).status_code==404
assert one.get('/pedido-compartido/mesa-compartida').status_code==404
print('SHARED_TABLE_V61_OK')
'''

def test_shared_cart_multi_phone_and_one_order():
    with tempfile.TemporaryDirectory(prefix='kiostap-table-share-') as directory:
        env={**os.environ,
             'MESA_DATA_DIR':directory,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1',
             'KIOSTAP_SHARED_TABLES':'1'}
        result=subprocess.run(
            [sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
            capture_output=True,text=True,timeout=100
        )
        assert result.returncode==0,result.stdout+'\n'+result.stderr
