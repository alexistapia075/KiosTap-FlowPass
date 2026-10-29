"""Tables, pending edits, split bills, tenant permissions and original cash ledger."""
import os,sys,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
from concurrent.futures import ThreadPoolExecutor
import server
with TestClient(server.app) as c:
 def req(m,p,t=None,d=None):return c.request(m,'/api'+p,headers={'Authorization':'Bearer '+t} if t else {},json=d)
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 def register(slug):return ok(req('POST','/register',d={'business_name':slug,'slug':slug,'name':'Owner','email':slug+'@test.invalid','password':'SecurePassword123!','template':'blank'}),201)
 a=register('restaurant-one');b=register('restaurant-two');t=a['token'];bid=a['business_id'];base='/businesses/'+bid
 table=ok(req('POST',base+'/tables',t,{'name':'Terraza 1','seats':4}),201)['id']
 assert req('GET',base+'/tables',b['token']).status_code==403
 assert req('PUT','/businesses/'+b['business_id']+'/tables/'+table,b['token'],{'name':'Alien','seats':2}).status_code==404
 assert req('POST',base+'/tables',t,{'name':'Terraza 1','seats':4}).status_code==409
 staff=ok(req('POST',base+'/staff',t,{'name':'Cashier','email':'cashier-restaurant@test.invalid','password':'SecurePassword123!','role':'cashier'}))['id']
 cashier=ok(req('POST','/login',d={'email':'cashier-restaurant@test.invalid','password':'SecurePassword123!'}))['token']
 assert req('POST',base+'/tables',cashier,{'name':'Forbidden','seats':4}).status_code==403
 p=ok(req('POST',base+'/products',t,{'name':'Coffee','category':'Drinks','price_cents':1234}),201)['id']
 ing=ok(req('POST',base+'/inventory/ingredients',t,{'name':'Coffee beans','unit':'portion','stock_milli':10000,'cost_per_unit_cents':100}),201)['id']
 ok(req('PUT',base+'/inventory/products/'+p+'/recipe',t,{'ingredients':[{'ingredient_id':ing,'quantity_milli':1000}]}))
 payload={'client_key':'restaurant-order-00001','table_id':table,'lines':[{'product_id':p,'quantity':4}]}
 order=ok(req('POST',base+'/orders',t,payload))['order'];oid=order['id']
 assert order['table_name']=='Terraza 1' and order['revision']==0
 assert ok(req('POST',base+'/orders',t,payload))['order']['id']==oid
 assert req('POST',base+'/orders',t,{**payload,'table_id':None}).status_code==409
 assert req('POST','/businesses/'+b['business_id']+'/orders',b['token'],{**payload,'client_key':'cross-table-order'}).status_code==422
 assert req('POST',base+'/orders',t,{**payload,'client_key':'takeout-table-order','mode':'takeout'}).status_code==422
 assert req('PUT',base+'/tables/'+table,t,{'name':'Terraza 1','seats':4,'active':False}).status_code==409
 with server.connection() as db:db.execute("UPDATE orders SET created_at='2000-01-01T00:00:00+00:00' WHERE id=?",(oid,))
 assert next(o for o in ok(req('GET',base+'/orders',t))['orders'] if o['id']==oid)['status']=='pending'
 edit={'client_key':'restaurant-edit-00001','expected_revision':0,'table_id':table,'customer':'Mesa cliente','reason':'Agregar una unidad','lines':[{'product_id':p,'quantity':5,'note':'Caliente'}]}
 edited=ok(req('PUT',base+'/orders/'+oid+'/pending',t,edit))['order']
 assert edited['total_cents']==6170 and edited['revision']==1
 assert ok(req('PUT',base+'/orders/'+oid+'/pending',t,edit))['order']['revision']==1
 assert req('PUT',base+'/orders/'+oid+'/pending',t,{**edit,'client_key':'stale-revision-key'}).status_code==409
 assert req('PUT',base+'/orders/'+oid+'/pending',cashier,{**edit,'expected_revision':1}).status_code==403
 split={'client_key':'restaurant-split-0001','expected_revision':1,'groups':[[2],[2],[1]]}
 assert req('POST',base+'/orders/'+oid+'/split',t,{**split,'groups':[[1],[1]]}).status_code==422
 assert req('POST',base+'/orders/'+oid+'/split',b['token'],split).status_code==403
 assert req('POST',base+'/orders/'+oid+'/split',cashier,split).status_code==403
 with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(lambda _:req('POST',base+'/orders/'+oid+'/split',t,split),range(3)))
 children=ok(results[0])['orders']
 assert all([o['id'] for o in ok(r)['orders']]==[o['id'] for o in children] for r in results)
 assert sum(x['total_cents'] for x in children)==6170 and len(children)==3
 assert ok(req('GET',base+'/inventory',t))['ingredients'][0]['stock_milli']==10000
 assert next(o for o in ok(req('GET',base+'/orders',t))['orders'] if o['id']==oid)['status']=='split'
 ok(req('POST',base+'/shift/open',t,{'opening_cents':0}))
 assert req('POST',base+'/orders/'+oid+'/status',t,{'status':'paid','received_cents':6170}).status_code==409
 assert req('POST',base+'/orders/'+children[0]['id']+'/status',cashier,{'status':'paid','received_cents':2468,'expected_revision':9}).status_code==409
 for child in children:
  pay={'status':'paid','received_cents':child['total_cents'],'expected_revision':0}
  ok(req('POST',base+'/orders/'+child['id']+'/status',cashier,pay))
  assert req('POST',base+'/orders/'+child['id']+'/status',cashier,pay).status_code==409
 assert ok(req('GET',base+'/shift',t))['shift']['expected_cents']==6170
 assert ok(req('GET',base+'/inventory',t))['ingredients'][0]['stock_milli']==5000
 with server.connection() as db:
  assert db.execute("SELECT count(*) FROM cash_events WHERE business_id=? AND kind='sale'",(bid,)).fetchone()[0]==3
  assert db.execute('SELECT sum(total_cents) FROM orders WHERE business_id=? AND paid_at IS NOT NULL',(bid,)).fetchone()[0]==6170
 assert req('PUT',base+'/orders/'+children[0]['id']+'/pending',t,{**edit,'client_key':'paid-edit-rejected','expected_revision':1}).status_code==409
 # Real public QR order and private tracking of its divided accounts.
 with TestClient(server.app) as guest:
  assert guest.get('/api/public/restaurant-one').status_code==200
  assert guest.get('/api/public/restaurant-one/tables/'+table).json()['name']=='Terraza 1'
  assert guest.get('/api/public/restaurant-two/tables/'+table).status_code==422
  assert guest.get('/api/public/restaurant-one/qr.png?table='+table).headers['content-type']=='image/png'
  public=ok(guest.post('/api/public/restaurant-one/orders',json={**payload,'client_key':'public-table-order-key'}),201)
  publicid=public['order']['id']
  parts=ok(req('POST',base+'/orders/'+publicid+'/split',t,{'client_key':'public-split-order-key','expected_revision':0,'groups':[[2],[2]]}))['orders']
  url='/api/public/restaurant-one/track/'+publicid+'?token='+public['tracking_token']
  tracking=guest.get(url).json();assert tracking['status']=='split' and len(tracking['accounts'])==2
  assert guest.get('/api/public/restaurant-two/track/'+publicid+'?token='+public['tracking_token']).status_code==404
  assert 'customer' not in str(tracking) and 'tracking_hash' not in str(tracking)
  ok(req('POST',base+'/orders/'+parts[0]['id']+'/status',t,{'status':'paid','received_cents':parts[0]['total_cents']}))
  assert guest.get(url).json()['accounts'][0]['status']=='paid'
 print('RESTAURANT_OPERATIONS_OK')
'''
def test_integrated_restaurant_operations():
 with tempfile.TemporaryDirectory() as d:
  p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env={**os.environ,'MESA_DATA_DIR':d,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1'},capture_output=True,text=True,timeout=100)
  assert p.returncode==0,p.stdout+p.stderr
