"""Commission settlement, cash-flow reconciliation, expenses, tenancy, idempotent references."""
import os,sys,tempfile,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
import server
from datetime import datetime,timezone,timedelta
from fastapi.testclient import TestClient
with TestClient(server.app) as c:
 def r(m,p,t=None,body=None):return c.request(m,'/api'+p,headers={'Authorization':'Bearer '+t} if t else {},json=body)
 def ok(res,n=200):assert res.status_code==n,(res.status_code,res.text);return res.json()
 def reg(s):return ok(r('POST','/register',body={'business_name':s,'slug':s,'name':'Owner','email':s+'@test.invalid','password':'TestPassword2026!!','template':'blank'}),201)
 a=reg('flow34-a');b=reg('flow34-b');ad=reg('flow34-admin');bid=a['business_id'];tok=a['token'];other=b['token'];root='/flowpass/businesses/'+bid
 with server.connection() as db: db.execute('UPDATE users SET is_platform_admin=1 WHERE email=?',('flow34-admin@test.invalid',))
 until=(datetime.now(timezone.utc)+timedelta(days=35)).isoformat()
 ok(r('PUT',f'/platform/businesses/{bid}/flowpass-license',ad['token'],{'active':True,'paid_until':until,'payment_reference':'FP34-TEST-A'}))
 ok(r('PUT',f'/platform/businesses/{bid}',ad['token'],{'active':True,'subscription':'flowpass_only'}))
 ok(r('PUT',root+'/settings',tok,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte']}))
 sid=ok(r('GET',root+'/finance',tok))['services'][0]['id']
 ok(r('PUT',root+'/finance/services/'+sid,tok,{'name':'Corte','price_cents':30000,'minutes':30}))
 pro=ok(r('POST',root+'/appointments/professionals',tok,{'name':'Cata','days':[0,1,2,3,4,5,6],'opens':'09:00','closes':'18:00'}),201)['id']
 ok(r('PUT',root+'/finance/commissions',tok,{'professional_id':pro,'rate_bps':2000}))
 ok(r('POST',root+'/finance/shift/open',tok,{'opening_cents':10000}))
 sale=ok(r('POST',root+'/finance/charges',tok,{'service_id':sid,'method':'cash','received_cents':30000,'professional_id':pro,'client_key':'v34-sale-0011111111'}),201)['sale']
 assert sale['commission_cents']==6000
 assert r('POST',root+'/finance/payouts',other,{'professional_id':pro,'amount_cents':1000,'method':'transfer','reference':'P-001'}).status_code==403
 p={'professional_id':pro,'amount_cents':2500,'method':'cash','reference':'NOM-1','note':'Primer abono'}
 ok(r('POST',root+'/finance/payouts',tok,p),201)
 assert r('POST',root+'/finance/payouts',tok,p).status_code==409
 assert r('POST',root+'/finance/payouts',tok,{**p,'amount_cents':5000,'reference':'NOM-2'}).status_code==409
 exp={'category':'insumos','description':'Shampoo','amount_cents':3200,'method':'cash','reference':'GAST-1'}
 ok(r('POST',root+'/finance/expenses',tok,exp),201)
 assert r('POST',root+'/finance/expenses',tok,exp).status_code==409
 assert r('POST',root+'/finance/expenses',other,{**exp,'reference':'GAST-2'}).status_code==403
 res=ok(r('GET',root+'/finance',tok))
 assert res['commission_staff'][0]['paid_cents']==2500
 assert res['commission_staff'][0]['due_cents']==3500
 assert res['expense_total_cents']==3200
 assert res['expected_cents']==34300, res['expected_cents']
 assert len(res['expenses'])==1 and len(res['payouts'])==1
 assert r('GET',root+'/finance',other).status_code==403
 assert r('GET','/flowpass/public-base').json()['base_url'].startswith('http')
 print('FLOW_V34_OK')
'''
def test_payroll_and_expenses():
 with tempfile.TemporaryDirectory(prefix='v34-') as directory:
  env={**os.environ,'MESA_DATA_DIR':directory,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=80)
  assert run.returncode==0,run.stdout+'\n'+run.stderr
  assert 'FLOW_V34_OK' in run.stdout
