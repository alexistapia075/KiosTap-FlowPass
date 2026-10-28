import os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def r(method,url,token=None,json=None):
  return c.request(method,'/api'+url,json=json,headers={'Authorization':'Bearer '+token} if token else {})
 def good(res,code=200):
  assert res.status_code==code,(res.status_code,res.text)
  return res.json()
 user=good(r('POST','/register',json={'business_name':'Restaurante','slug':'resto-cap-v39','name':'Dueña','email':'duena@example.invalid','password':'Dueña123456789012!'}),201)
 admin=good(r('POST','/register',json={'business_name':'Admin','slug':'admin-cap-v39','name':'Admin','email':'admcap@example.invalid','password':'Dueña123456789012!'}),201)
 with server.connection() as db: db.execute("UPDATE users SET is_platform_admin=1 WHERE email='admcap@example.invalid'")
 bid=user['business_id'];owner=user['token'];a=admin['token']
 orig=good(r('GET','/platform/plans',a))['plans']['kiostap_esencial']
 assert orig['kiosk_staff_limit']==2
 code1=good(r('POST',f'/platform/businesses/{bid}/plan-codes',a,{'plan':'kiostap_esencial','reference':'REFERENCE-PAYMENT-1000'}),201)['code']
 edited=good(r('PUT','/platform/plans/kiostap_esencial',a,{'price_mxn':orig['price_mxn'],'included_employees':None,'extra_price_mxn':None,'kiosk_staff_limit':4,'features':orig['features'],'available':True,'revision':orig['revision'],'reason':'Cambiar cupo para nuevos negocios'}))
 assert edited['revision']==1
 old=good(r('POST',f'/businesses/{bid}/activate-plan',owner,{'code':code1}))
 assert old['kiosk_employee_limit']==2,old
 code2=good(r('POST',f'/platform/businesses/{bid}/plan-codes',a,{'plan':'kiostap_esencial','reference':'REFERENCE-PAYMENT-1001'}),201)['code']
 new=good(r('POST',f'/businesses/{bid}/activate-plan',owner,{'code':code2}))
 assert new['kiosk_employee_limit']==4,new
 assert r('PUT','/platform/plans/kiostap_esencial',owner,{'price_mxn':299,'included_employees':None,'extra_price_mxn':None,'kiosk_staff_limit':100,'features':['A'],'available':True,'revision':1,'reason':'Unauthorized action'}).status_code==403
 print('CAP_EDITOR_V39_OK')
'''
def test_edit_caps_preserves_issued_codes():
 with tempfile.TemporaryDirectory(prefix='kios-v39-editor-') as directory:
  env={**os.environ,'MESA_DATA_DIR':directory,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
  assert run.returncode==0,run.stdout+'\n'+run.stderr
  assert 'CAP_EDITOR_V39_OK' in run.stdout
