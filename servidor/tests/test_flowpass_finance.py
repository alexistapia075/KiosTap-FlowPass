"""FlowPass POS stays tenant-scoped, licensed, idempotent and separate from orders till."""
import os,sys,tempfile,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
import server
from fastapi.testclient import TestClient
from datetime import datetime,timezone,timedelta
with TestClient(server.app) as c:
 def req(method,path,token=None,data=None):
  return c.request(method,'/api'+path,headers={'Authorization':'Bearer '+token} if token else {},json=data)
 def ok(res,status=200):
  assert res.status_code==status,(res.status_code,res.text)
  return res.json()
 one=ok(req('POST','/register',data={'business_name':'Salon Estrella','slug':'salon-estrella','name':'Owner Salon','email':'salon@test.invalid','password':'LongPassword01234!','template':'blank'}),201)
 two=ok(req('POST','/register',data={'business_name':'Restaurante Rosa','slug':'restaurante-rosa','name':'Owner Rosa','email':'rosa@test.invalid','password':'LongPassword22222!','template':'blank'}),201)
 bid=one['business_id'];other=two['business_id'];token=one['token'];other_token=two['token'];base=f'/flowpass/businesses/{bid}/finance'
 assert req('GET',base,token).status_code==403
 admin=ok(req('POST','/register',data={'business_name':'Admin Control','slug':'admin-control','name':'Admin','email':'admin@test.invalid','password':'PasswordAdmin2026!!','template':'blank'}),201)
 with server.connection() as con:con.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@test.invalid'")
 admin_token=admin['token']
 next_month=(datetime.now(timezone.utc)+timedelta(days=30)).isoformat()
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',admin_token,{'active':True,'paid_until':next_month,'payment_reference':'TEST-FP-REF-2026'}))
 ok(req('PUT',f'/platform/businesses/{other}/flowpass-license',admin_token,{'active':True,'paid_until':next_month,'payment_reference':'TEST-FP-REF-2026-B'}))
 # Independent: FlowPass-only business has no KiosTap order/cash routes.
 ok(req('PUT',f'/platform/businesses/{bid}',admin_token,{'active':True,'subscription':'flowpass_only'}))
 assert req('GET',f'/businesses/{bid}/shift',token).status_code==403
 assert req('GET',f'/businesses/{bid}/orders',token).status_code==403
 assert req('GET',base,other_token).status_code==403
 f=ok(req('GET',base,token))
 assert not f['shift'] and f['totals']['net_cents']==0
 assert f['services']==[], 'La categoría de turnos no debe crear un servicio cobrable'
 created=ok(req('POST',base+'/services',token,{'name':'Corte','price_cents':0,'minutes':25}),201)
 srv=next(s for s in ok(req('GET',base,token))['services'] if s['id']==created['id'])
 charge={'service_id':srv['id'],'customer':'Mara','ticket_id':None,'method':'cash','received_cents':40000,'client_key':'unique-charge-one-001'}
 assert req('POST',base+'/charges',token,charge).status_code==409
 # Cannot charge an unpriced service. Cashier cannot define prices.
 ok(req('POST',base+'/shift/open',token,{'opening_cents':10000}))
 assert req('POST',base+'/charges',token,charge).status_code==409
 ok(req('PUT',base+'/services/'+srv['id'],token,{'name':srv['name'],'price_cents':28000,'minutes':25}))
 sale=ok(req('POST',base+'/charges',token,charge),201)['sale'];assert sale['amount_cents']==28000
 assert ok(req('POST',base+'/charges',token,charge),201)['duplicate']
 assert req('POST',base+'/charges',token,{**charge,'client_key':'other-key-12345678','received_cents':20000}).status_code==422
 f=ok(req('GET',base,token));assert f['expected_cents']==38000 and f['totals']['net_cents']==28000
 # Recorded non-cash sales count in revenue but not cash drawer.
 two_charge=ok(req('POST',base+'/charges',token,{**charge,'method':'transfer','received_cents':None,'client_key':'another-charge-2002'}),201)
 f=ok(req('GET',base,token));assert f['expected_cents']==38000 and f['totals']['net_cents']==56000
 assert req('POST',base+'/sales/'+sale['id']+'/refund',other_token,{'reason':'Cliente insatisfecho'}).status_code==403
 ok(req('POST',base+'/sales/'+sale['id']+'/refund',token,{'reason':'Servicio cancelado'}))
 assert req('POST',base+'/sales/'+sale['id']+'/refund',token,{'reason':'Duplicado intencional'}).status_code==409
 f=ok(req('GET',base,token));assert f['expected_cents']==10000 and f['totals']['net_cents']==28000
 assert req('POST',base+'/shift/movement',token,{'kind':'out','amount_cents':20000,'note':'Exceso'}).status_code==409
 ok(req('POST',base+'/shift/movement',token,{'kind':'in','amount_cents':2000,'note':'Cambio extra'}))
 f=ok(req('GET',base,token));assert f['expected_cents']==12000
 close=ok(req('POST',base+'/shift/close',token,{'counted_cents':12000}));assert close['difference_cents']==0
 assert req('POST',base+'/charges',token,{**charge,'client_key':'yet-another-charge-0003'}).status_code==409
 ok(req('POST',base+'/shift/open',token,{'opening_cents':0}))
 new=ok(req('GET',base,token));assert new['expected_cents']==0
 # No FlowPass sale shows up inside KiosTap order reporting for the other tenant.
 other_report=ok(req('GET',f'/businesses/{other}/reports',other_token));assert other_report['net_cents']==0
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',admin_token,{'active':False}))
 assert req('GET',base,token).status_code==403
 assert req('POST',base+'/charges',token,{**charge,'client_key':'revoke-charge-test-0003'}).status_code==403
 print('FLOWPASS_FINANCE_OK')
'''
def test_flowpass_finance_independent():
 with tempfile.TemporaryDirectory(prefix='flowpass-finance-') as folder:
  env={**os.environ,'MESA_DATA_DIR':folder,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=60)
  assert run.returncode==0,run.stdout+'\n'+run.stderr
  assert 'FLOWPASS_FINANCE_OK' in run.stdout
