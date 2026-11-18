"""Payment timing integration: business settings, QR orders and anti-duplicate safety.
Tests use a temporary SQLite database; never touch production businesses.
"""
import os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as owner,TestClient(server.app) as guest:
 def ok(resp,code=200):
  assert resp.status_code==code,(resp.status_code,resp.text)
  return resp.json()
 account=ok(owner.post('/api/register',headers={'X-KiosTap-Cookie-Auth':'1'},json={
  'business_name':'Pago flexible','slug':'pago-flexible-test','name':'Propietario',
  'email':'owner-flexible@sample.invalid','password':'SafePassword!2026',
  'template':'blank','accept_terms':True,'acknowledge_privacy':True}),201)
 bid=account['business_id'];base='/api/businesses/'+bid
 headers={'X-CSRF-Token':owner.cookies['kt_csrf']}
 table=ok(owner.post(base+'/tables',headers=headers,json={'name':'Mesa 1','seats':4}),201)['id']
 product=ok(owner.post(base+'/products',headers=headers,json={'name':'Taco','category':'Comida','price_cents':5000}),201)['id']
 settings=ok(owner.put(base+'/finance/settings',headers=headers,json={'payment_mode':'flexible'}))
 assert settings['payment_mode']=='flexible'
 assert ok(guest.get('/api/public/pago-flexible-test'))['business']['payment_mode']=='flexible'
 def order(key,choice,table_id=table,mode='here'):
  return guest.post('/api/public/pago-flexible-test/orders',json={
   'client_key':key,'mode':mode,'table_id':table_id,
   'payment_timing':choice,'lines':[{'product_id':product,'quantity':1}]})
 after=ok(order('after-choice-unique-111','after'),201)['order']
 assert after['qr_mode']=='staff_approval' and after['status']=='pending'
 before=ok(order('before-choice-unique-11','before'),201)['order']
 assert before['qr_mode']=='pay_first'
 assert order('after-choice-unique-111','before').status_code==409
 assert order('reject-after-takeout-1','after',None,'takeout').status_code==422
 assert order('missing-choice-unique',None).status_code==422
 assert ok(order('after-choice-unique-111','after'),201)['order']['id']==after['id']
 # Later changes must not mutate the existing order's selected payment rule.
 ok(owner.put(base+'/finance/settings',headers=headers,json={'payment_mode':'before'}))
 assert order('new-after-disabled-11','after').status_code==422
 existing=ok(owner.get(base+'/orders'))['orders']
 assert next(o for o in existing if o['id']==after['id'])['qr_mode']=='staff_approval'
 print('PAYMENT_TIMING_QR_ISOLATION_AND_REPLAY_OK')
"""
def test_payment_timing_qr():
 with tempfile.TemporaryDirectory(prefix='kiostap-payment-choice-') as data:
  env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0',
       'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1'}
  r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                   capture_output=True,text=True,timeout=100)
  assert r.returncode==0,r.stdout+'\n'+r.stderr
