"""Preparation before payment; roles, mixed tenders, retries, isolation and accounting."""
import os,sys,tempfile,subprocess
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
 a=ok(req('POST','/register',d={'business_name':'Service','slug':'service-test','name':'Owner','email':'service@test.invalid','password':'SecurePassword123!','template':'blank'}),201);t=a['token'];bid=a['business_id'];base='/businesses/'+bid
 def staff(role):
  uid=ok(req('POST',base+'/staff',t,{'name':role,'email':role+'@test.invalid','password':'SecurePassword123!','role':role,'flowpass':False}))['id']
  return uid,ok(req('POST','/login',d={'email':role+'@test.invalid','password':'SecurePassword123!'}))['token']
 wid,w=staff('waiter');kid,k=staff('kitchen');cid,cash=staff('cashier')
 assert ok(req('GET','/me',w))['businesses'][0]['role']=='waiter'
 assert next(x for x in ok(req('GET',base+'/staff',t))['staff'] if x['id']==wid)['role']=='waiter'
 p=ok(req('POST',base+'/products',t,{'name':'Meal','category':'Food','price_cents':10000}),201)['id']
 ing=ok(req('POST',base+'/inventory/ingredients',t,{'name':'Portion','unit':'portion','stock_milli':10000,'cost_per_unit_cents':1000}),201)['id']
 ok(req('PUT',base+'/inventory/products/'+p+'/recipe',t,{'ingredients':[{'ingredient_id':ing,'quantity_milli':1000}]}))
 def neworder(key):return ok(req('POST',base+'/orders',w,{'client_key':key,'lines':[{'product_id':p,'quantity':1}]}))['order']
 def get(oid):return next(o for o in ok(req('GET',base+'/orders',t))['orders'] if o['id']==oid)
 o=neworder('service-order-00001');oid=o['id'];path=base+'/orders/'+oid
 assert req('POST',base+'/orders',cash,{'client_key':'cashier-no-orders','lines':[{'product_id':p,'quantity':1}]}).status_code==403
 prep={'client_key':'prepare-order-0001','expected_revision':0,'stage':'preparing'}
 assert req('POST',path+'/kitchen',cash,prep).status_code==403
 with ThreadPoolExecutor(max_workers=3) as pool:rs=list(pool.map(lambda _:req('POST',path+'/kitchen',w,prep),range(3)))
 assert [r.status_code for r in rs]==[200]*3
 assert get(oid)['kitchen_stage']=='preparing' and get(oid)['status']=='pending'
 assert ok(req('GET',base+'/inventory',t))['ingredients'][0]['stock_milli']==9000
 assert req('POST',path+'/status',t,{'status':'cancelled'}).status_code==409
 assert req('POST',path+'/split',t,{'client_key':'split-prepared-no','expected_revision':1,'groups':[[1],[0]]}).status_code==409
 ready={'client_key':'ready-order-00001','expected_revision':1,'stage':'ready'}
 assert req('POST',path+'/kitchen',w,ready).status_code==403
 ok(req('POST',path+'/kitchen',k,ready))
 ok(req('POST',path+'/kitchen',w,{'client_key':'deliver-order-001','expected_revision':2,'stage':'delivered'}))
 with server.connection() as db:db.execute("UPDATE orders SET created_at='2000-01-01T00:00:00Z' WHERE id=?",(oid,))
 assert get(oid)['status']=='pending'
 ok(req('POST',base+'/shift/open',t,{'opening_cents':1000}));sh=ok(req('GET',base+'/shift',t))['shift']['id']
 pay={'client_key':'service-payment-001','expected_revision':3,'shift_id':sh,'tenders':[{'method':'cash','amount_cents':3000,'tip_cents':200,'received_cents':5000},{'method':'card','amount_cents':2000,'tip_cents':100}]}
 assert req('POST',path+'/payments',w,pay).status_code==403
 assert req('POST',path+'/payments',k,pay).status_code==403
 with ThreadPoolExecutor(max_workers=3) as pool:rs=list(pool.map(lambda _:req('POST',path+'/payments',cash,pay),range(3)))
 assert [r.status_code for r in rs]==[200]*3
 assert rs[0].json()['change_cents']==1800 and rs[0].json()['remaining_cents']==5000
 assert req('POST',path+'/payments',cash,{**pay,'tenders':[{'method':'card','amount_cents':1}]}).status_code==409
 assert ok(req('GET',base+'/shift',t))['shift']['expected_cents']==4200
 assert ok(req('GET',base+'/reports',t))['total_cents']==5000
 assert req('POST',path+'/status',cash,{'status':'paid','received_cents':10000}).status_code==409
 over={'client_key':'service-overpayment','expected_revision':4,'shift_id':sh,'tenders':[{'method':'card','amount_cents':5001}]}
 assert req('POST',path+'/payments',cash,over).status_code==409
 pay2={**over,'client_key':'service-payment-002','tenders':[{'method':'transfer','amount_cents':5000}]}
 ok(req('POST',path+'/payments',cash,pay2));assert get(oid)['status']=='delivered' and get(oid)['paid_at']
 assert ok(req('GET',base+'/inventory',t))['ingredients'][0]['stock_milli']==9000
 assert ok(req('GET',base+'/reports',t))['total_cents']==10000
 assert req('POST',path+'/refund',t,{'reason':'Old refund is blocked'}).status_code==409
 payments=ok(req('GET',path+'/payments',t))['payments'];card=next(x for x in payments if x['method']=='card');cashp=next(x for x in payments if x['method']=='cash')
 refund={'client_key':'service-refund-001','expected_revision':5,'shift_id':sh,'payment_id':card['id'],'amount_cents':500,'tip_cents':50,'reason':'Cliente pidió devolución'}
 assert req('POST',path+'/payment-refunds',cash,refund).status_code==403
 ok(req('POST',path+'/payment-refunds',t,refund));ok(req('POST',path+'/payment-refunds',t,refund))
 assert ok(req('GET',base+'/shift',t))['shift']['expected_cents']==4200
 assert ok(req('GET',base+'/reports',t))['total_cents']==9500
 r2={**refund,'client_key':'service-refund-002','expected_revision':6,'payment_id':cashp['id'],'amount_cents':1000,'tip_cents':100}
 ok(req('POST',path+'/payment-refunds',t,r2));assert ok(req('GET',base+'/shift',t))['shift']['expected_cents']==3100
 assert ok(req('GET',base+'/reports',t))['total_cents']==8500
 assert req('POST',path+'/payment-refunds',t,{**r2,'client_key':'refund-over-limit','expected_revision':7,'amount_cents':2001}).status_code==409
 assert get(oid)['paid_at'] and get(oid)['settled_cents']==10000
 summary=ok(req('GET',base+'/shift/tender-summary',t));assert next(x for x in summary['methods'] if x['method']=='cash')['refund_cents']==1000
 ok(req('POST',base+'/shift/close',t,{'counted_cents':3100}));ok(req('POST',base+'/shift/open',t,{'opening_cents':2000}))
 ok(req('POST',path+'/payments',cash,pay));ok(req('POST',path+'/payment-refunds',t,r2))
 assert ok(req('GET',base+'/shift',t))['shift']['expected_cents']==2000
 # Cancellation preserves consumed stock and requires all tenders/tips returned.
 assert req('POST',path+'/service-cancel',t,{'client_key':'cancel-with-money','expected_revision':7,'reason':'Cancelación solicitada'}).status_code==409
 extra_product=ok(req('POST',base+'/products',t,{'name':'Extra meal','category':'Food','price_cents':1000,'extras':[{'name':'Extra portion','price_cents':200}]}),201)['id']
 extra=next(x for x in ok(req('GET',base+'/products',t))['products'] if x['id']==extra_product)['extras'][0]['id']
 ok(req('PUT',base+'/inventory/products/'+extra_product+'/recipe',t,{'ingredients':[{'ingredient_id':ing,'quantity_milli':1000}]}))
 ok(req('PUT',base+'/inventory/products/'+extra_product+'/extras/'+extra+'/recipe',t,{'ingredients':[{'ingredient_id':ing,'quantity_milli':500}]}))
 eo=ok(req('POST',base+'/orders',w,{'client_key':'service-extra-order','lines':[{'product_id':extra_product,'quantity':2,'extra_ids':[extra]}]}))['order']
 assert eo['items'][0]['extras'][0]['id']==extra
 ep=base+'/orders/'+eo['id'];dispatch={'client_key':'extra-send-kitchen','expected_revision':0,'stage':'preparing'}
 ok(req('POST',ep+'/kitchen',w,dispatch))
 assert ok(req('GET',base+'/inventory',t))['ingredients'][0]['stock_milli']==6000
 with server.connection() as db:
  cost=db.execute('SELECT * FROM inventory_order_costs WHERE order_id=?',(eo['id'],)).fetchone()
  assert cost['complete']==1 and cost['estimated_cost_cents']==3000
 cancel={'client_key':'extra-cancel-order','expected_revision':1,'reason':'El cliente se retiró'}
 ok(req('POST',ep+'/service-cancel',t,cancel));ok(req('POST',ep+'/service-cancel',t,cancel))
 assert get(eo['id'])['status']=='cancelled'
 assert ok(req('GET',base+'/inventory',t))['ingredients'][0]['stock_milli']==6000
 # Insufficient combined base+extra stock rolls back all consumption and kitchen state.
 too_many=ok(req('POST',base+'/orders',w,{'client_key':'service-extra-shortage','lines':[{'product_id':extra_product,'quantity':5,'extra_ids':[extra]}]}))['order']
 assert req('POST',base+'/orders/'+too_many['id']+'/kitchen',w,{**dispatch,'client_key':'extra-shortage-dispatch'}).status_code==409
 assert get(too_many['id'])['kitchen_stage'] is None
 assert ok(req('GET',base+'/inventory',t))['ingredients'][0]['stock_milli']==6000
 # Free orders can be prepared and delivered without an impossible positive tender.
 free=ok(req('POST',base+'/products',t,{'name':'Cortesía','category':'Food','price_cents':0}),201)['id']
 fo=ok(req('POST',base+'/orders',w,{'client_key':'free-service-order','lines':[{'product_id':free,'quantity':1}]}))['order']
 ok(req('POST',base+'/orders/'+fo['id']+'/kitchen',w,{**dispatch,'client_key':'free-service-prepare'}))
 assert get(fo['id'])['paid_at'] and get(fo['id'])['status']=='paid'
 # Independent business may not read, prepare, pay or refund these orders.
 b=ok(req('POST','/register',d={'business_name':'Other','slug':'service-other','name':'Owner','email':'other-service@test.invalid','password':'SecurePassword123!','template':'blank'}),201)
 for method,suffix,data in [('GET','/payments',None),('POST','/kitchen',dispatch),('POST','/payments',pay),('POST','/payment-refunds',refund)]:
  assert req(method,path+suffix,b['token'],data).status_code==403
 # Permissions are re-evaluated after revocation; prepared state never grants a role.
 ok(req('PUT',base+'/staff/'+wid+'/modules',t,{'modules':['catalog']}))
 assert req('POST',base+'/orders',w,{'client_key':'revoked-waiter-001','lines':[{'product_id':p,'quantity':1}]}).status_code==403
 assert c.get('/servicio').status_code==200
 assert c.get('/service_workflow.js').status_code==200
 print('SERVICE_WORKFLOW_OK')
'''
def test_service_workflow():
 with tempfile.TemporaryDirectory() as d:
  p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env={**os.environ,'MESA_DATA_DIR':d,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1'},capture_output=True,text=True,timeout=100)
  assert p.returncode==0,p.stdout+p.stderr
