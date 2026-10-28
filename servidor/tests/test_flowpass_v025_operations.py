"""Commission snapshots, segregation and detailed reconciliation."""
import os,sys,tempfile,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
import server
from fastapi.testclient import TestClient
from datetime import datetime,timezone,timedelta
with TestClient(server.app) as c:
 def req(m,p,t=None,d=None):return c.request(m,'/api'+p,headers={'Authorization':'Bearer '+t} if t else {},json=d)
 def ok(x,code=200):assert x.status_code==code,(x.status_code,x.text);return x.json()
 def register(n,slug,email):return ok(req('POST','/register',d={'business_name':n,'slug':slug,'name':'Owner','email':email,'password':'Password2026Strong!','template':'blank'}),201)
 a=register('Barber Norte','barber-norte','barber@test.invalid');b=register('Barber Sur','barber-sur','sur@test.invalid');ad=register('Admin','admin-v025','admin@test.invalid')
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@test.invalid'")
 bid=a['business_id'];t=a['token'];bt=b['token'];base='/flowpass/businesses/'+bid
 expiry=(datetime.now(timezone.utc)+timedelta(days=45)).isoformat()
 ok(req('PUT','/platform/businesses/'+bid+'/flowpass-license',ad['token'],{'active':True,'paid_until':expiry,'payment_reference':'TEST-V025'}))
 ok(req('PUT','/platform/businesses/'+bid,ad['token'],{'active':True,'subscription':'flowpass_only'}))
 ok(req('PUT',base+'/settings',t,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte','Barba']}))
 f=ok(req('GET',base+'/finance',t));s={x['name']:x for x in f['services']}
 for name,price in [('Corte',30000),('Barba',15000)]:ok(req('PUT',base+'/finance/services/'+s[name]['id'],t,{'name':name,'price_cents':price,'minutes':30}))
 pro=ok(req('POST',base+'/appointments/professionals',t,{'name':'Carla','days':[0,1,2,3,4,5],'opens':'09:00','closes':'18:00','active':True}),201)['id']
 assert req('PUT',base+'/finance/commissions',bt,{'professional_id':pro,'rate_bps':2000}).status_code==403
 assert req('PUT',base+'/finance/commissions',t,{'professional_id':'unknown','rate_bps':2000}).status_code==404
 ok(req('PUT',base+'/finance/commissions',t,{'professional_id':pro,'rate_bps':2000}))
 ok(req('POST',base+'/finance/shift/open',t,{'opening_cents':10000}))
 sale=ok(req('POST',base+'/finance/charges',t,{'service_id':s['Corte']['id'],'extra_service_ids':[s['Barba']['id']],'discount_cents':5000,'tip_cents':4000,'professional_id':pro,'method':'cash','received_cents':50000,'client_key':'abc-1250-commission-001'}),201)['sale']
 assert sale['amount_cents']==44000 and sale['commission_cents']==8000 and sale['commission_rate_bps']==2000,sale
 assert req('POST',base+'/finance/charges',t,{'service_id':s['Corte']['id'],'professional_id':'fake','method':'cash','received_cents':30000,'client_key':'abc-1250-invalid-pro'}).status_code==404
 ok(req('PUT',base+'/finance/commissions',t,{'professional_id':pro,'rate_bps':3000}))
 f=ok(req('GET',base+'/finance',t));assert f['sales'][0]['commission_cents']==8000
 assert f['shift_breakdown']['expected_cents']==54000
 assert f['commission_staff'][0]['commission_cents']==8000
 assert f['shift_breakdown']['cash_sales_cents']==44000
 assert f['shift_breakdown']['card_sales_cents']==0
 report=ok(req('GET',base+'/finance/reports',t));assert report['totals']['net_cents']==44000 and report['totals']['commissions_cents']==8000
 ok(req('POST',base+'/finance/shift/movement',t,{'kind':'out','amount_cents':2000,'note':'Retiro para insumos'}))
 closed=ok(req('POST',base+'/finance/shift/close',t,{'counted_cents':51500}));assert closed['difference_cents']==-500 and closed['breakdown']['expected_cents']==52000,closed
 assert closed['breakdown']['cash_out_cents']==2000
 ok(req('POST',base+'/finance/shift/open',t,{'opening_cents':70000}))
 ok(req('POST',base+'/finance/sales/'+sale['id']+'/refund',t,{'reason':'Atención cancelada después'}))
 f=ok(req('GET',base+'/finance',t));assert f['commission_staff'][0]['commission_cents']==0
 assert f['shift_breakdown']['cash_refunds_cents']==44000
 assert f['shift_breakdown']['expected_cents']==26000
 assert len(f['shift_history'])==2 and f['shift_history'][1]['difference_cents']==-500
 report=ok(req('GET',base+'/finance/reports',t));assert report['totals']['net_cents']==0 and report['totals']['refunded_cents']==44000
 assert req('GET',base+'/finance/reports',bt).status_code==403
 assert req('GET',base+'/finance/reports?from_day=2026-12-31&to_day=2026-01-01',t).status_code==422
 print('FLOWPASS_V025_OPERATIONS_OK')
'''
def test_operations_v025():
 with tempfile.TemporaryDirectory(prefix='flowpass-v025-') as directory:
  env={**os.environ,'MESA_DATA_DIR':directory,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
  assert run.returncode==0,run.stdout+'\n'+run.stderr
  assert 'FLOWPASS_V025_OPERATIONS_OK' in run.stdout
