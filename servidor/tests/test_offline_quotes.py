"""Offline drafts must revalidate price and preserve uncertain delivery identity."""
from test_launch_hardening import run

def test_quote_retry_permissions_and_catalog_changes():
 run(r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 a=c.post('/api/register',json={'business_name':'Offline Test','slug':'offline-test','name':'Owner','email':'offline@test.invalid','password':'SecurePassword!123','template':'blank'}).json()
 bid=a['business_id'];h={'Authorization':'Bearer '+a['token']};base='/api/businesses/'+bid
 product={'name':'Coffee','category':'Drink','price_cents':5000}
 pid=c.post(base+'/products',json=product,headers=h).json()['id']
 payload={'client_key':'offline-quote-retry-001','expected_total_cents':5000,'lines':[{'product_id':pid,'quantity':1}]}
 assert c.post(base+'/orders',json=payload).status_code in (401,403)
 assert c.put(base+'/products/'+pid,json={**product,'price_cents':6000},headers=h).status_code==200
 assert c.post(base+'/orders',json=payload,headers=h).status_code==422
 with server.connection() as db:assert db.execute('select count(*) from orders').fetchone()[0]==0
 payload['expected_total_cents']=6000
 first=c.post(base+'/orders',json=payload,headers=h);assert first.status_code==200,first.text
 assert c.put(base+'/products/'+pid,json={**product,'price_cents':7000},headers=h).status_code==200
 again=c.post(base+'/orders',json=payload,headers=h)
 assert again.status_code==200 and again.json()['order']['id']==first.json()['order']['id']
 assert again.json()['order']['total_cents']==6000
 assert c.post(base+'/orders',json={**payload,'expected_total_cents':7000},headers=h).status_code==409
 assert c.post(base+'/orders',json={**payload,'client_key':'offline-quote-new-002'},headers=h).status_code==422
 with server.connection() as db:assert db.execute('select count(*) from orders').fetchone()[0]==1
''')
