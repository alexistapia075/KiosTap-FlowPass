"""Regression: generated commissions, payment availability and balance agree."""
import os,sys,tempfile,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
import server
from fastapi.testclient import TestClient
from datetime import datetime,timezone,timedelta
with TestClient(server.app) as c:
 def r(m,p,t=None,d=None):return c.request(m,'/api'+p,headers={'Authorization':'Bearer '+t} if t else {},json=d)
 def ok(x,n=200):assert x.status_code==n,(x.status_code,x.text);return x.json()
 def reg(s):return ok(r('POST','/register',d={'business_name':s,'slug':s,'name':'Owner','email':s+'@test.invalid','password':'TestPassword2026!!','template':'blank'}),201)
 a,b,admin=reg('commission37-a'),reg('commission37-b'),reg('commission37-admin')
 bid=a['business_id'];t=a['token'];other=b['token'];base='/flowpass/businesses/'+bid
 with server.connection() as con:con.execute("UPDATE users SET is_platform_admin=1 WHERE email=?",('commission37-admin@test.invalid',))
 expiry=(datetime.now(timezone.utc)+timedelta(days=35)).isoformat()
 ok(r('PUT','/platform/businesses/'+bid+'/flowpass-license',admin['token'],{'active':True,'paid_until':expiry,'payment_reference':'REGRESSION-037'}))
 ok(r('PUT','/platform/businesses/'+bid,admin['token'],{'active':True,'subscription':'flowpass_only'}))
 ok(r('PUT',base+'/settings',t,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte']}))
 svc=ok(r('GET',base+'/finance',t))['services'][0]
 ok(r('PUT',base+'/finance/services/'+svc['id'],t,{'name':'Corte','price_cents':14000,'minutes':30}))
 pro=ok(r('POST',base+'/appointments/professionals',t,{'name':'PEPE','days':[0,1,2,3,4,5,6],'opens':'09:00','closes':'19:00'}),201)['id']
 ok(r('PUT',base+'/finance/commissions',t,{'professional_id':pro,'rate_bps':1000}))
 ok(r('POST',base+'/finance/shift/open',t,{'opening_cents':10000}))
 for i in range(2):
  s=ok(r('POST',base+'/finance/charges',t,{'service_id':svc['id'],'professional_id':pro,'method':'cash','received_cents':14000,'client_key':'regression37-sale-'+str(i)+'-1234'}),201)['sale']
  assert s['commission_cents']==1400,s
 def account(expected_earned,expected_paid,expected_due):
  d=ok(r('GET',base+'/finance',t));p=next(p for p in d['commission_staff'] if p['id']==pro)
  assert (p['commission_cents'],p['paid_cents'],p['due_cents'])==(expected_earned,expected_paid,expected_due),p
  assert d['commission_totals']=={'earned_cents':expected_earned,'paid_cents':expected_paid,'due_cents':expected_due},d['commission_totals']
 account(2800,0,2800)
 assert r('POST',base+'/finance/payouts',other,{'professional_id':pro,'amount_cents':2800,'method':'transfer','reference':'X-OTHER'}).status_code==403
 ok(r('POST',base+'/finance/payouts',t,{'professional_id':pro,'amount_cents':1000,'method':'transfer','reference':'REGRESSION-PART-1'}),201)
 account(2800,1000,1800)
 too_much=r('POST',base+'/finance/payouts',t,{'professional_id':pro,'amount_cents':1801,'method':'transfer','reference':'REGRESSION-TOO-MUCH'})
 assert too_much.status_code==409,too_much.text
 ok(r('POST',base+'/finance/payouts',t,{'professional_id':pro,'amount_cents':1800,'method':'cash','reference':'REGRESSION-FINAL-1'}),201)
 account(2800,2800,0)
 assert r('POST',base+'/finance/payouts',t,{'professional_id':pro,'amount_cents':100,'method':'transfer','reference':'REGRESSION-OVERPAY'}).status_code==409
 print('FLOWPASS_V037_OK')
'''
def test_v037_commission_balance_consistency():
 with tempfile.TemporaryDirectory(prefix='flowpass-v037-') as folder:
  env={**os.environ,'MESA_DATA_DIR':folder,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=80)
  assert p.returncode==0,p.stdout+'\n'+p.stderr
  assert 'FLOWPASS_V037_OK' in p.stdout
