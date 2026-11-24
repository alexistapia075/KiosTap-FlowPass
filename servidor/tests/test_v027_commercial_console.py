"""Commercial console security and end-to-end license management."""
import os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from datetime import datetime,timezone,timedelta
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def request(method,path,token=None,data=None):
  return c.request(method,'/api'+path,json=data,headers=({'Authorization':'Bearer '+token} if token else {}))
 def ok(resp,code=200):
  assert resp.status_code==code,(resp.status_code,resp.text)
  return resp.json()
 def register(name,slug,email):
  return ok(request('POST','/register',data={'business_name':name,'slug':slug,'name':'Propietario','email':email,'password':'PasswordDePrueba12345!','template':'blank'}),201)
 a=register('Barberia Norte','barberia-norte','norte@example.invalid')
 b=register('Cafe del Parque','cafe-del-parque','parque@example.invalid')
 adm=register('Empresa Admin','empresa-admin','admin@example.invalid')
 # La sesión cookie de v0.44 persistiría tras registrar el admin.
 # Limpiar la cookie asegura que el siguiente GET realmente carezca de autenticación.
 c.cookies.clear()
 bid=a['business_id'];owner=a['token'];other=b['token'];admin=adm['token']
 with server.connection() as db:
  db.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@example.invalid'")
 assert request('GET','/platform/console/overview').status_code in (401,403)
 assert request('GET','/platform/console/overview',owner).status_code==403
 assert request('GET','/platform/console/businesses/'+bid,owner).status_code==403
 assert request('GET','/platform/console/businesses/'+bid,other).status_code==403
 assert request('GET','/platform/console/businesses/unknown',admin).status_code==404
 overview=ok(request('GET','/platform/console/overview',admin))
 assert overview['total_businesses']==3
 assert overview['counts']['unlicensed']==3
 assert overview['active_monthly_reference_mxn']==0
 assert len(overview['businesses'])==3
 issued=ok(request('POST','/platform/businesses/'+bid+'/plan-codes',admin,{'plan':'flowpass_negocio','days':30,'extra_employees':2,'reference':'PAGO-VERIFICADO-002'}),201)
 assert issued['monthly_price_mxn']==547
 v=ok(request('GET','/platform/console/overview',admin))
 bx=next(x for x in v['businesses'] if x['id']==bid)
 assert bx['pending_codes']==1 and bx['status']=='unlicensed'
 assert issued['code'] not in str(v)
 detail=ok(request('GET','/platform/console/businesses/'+bid,admin))
 assert detail['owner']['email']=='norte@example.invalid'
 assert detail['codes'][0]['status']=='pending'
 assert detail['codes'][0]['reference']=='PAGO-VERIFICADO-002'
 assert 'code_hash' not in detail['codes'][0]
 assert issued['code'] not in str(detail)
 spare=ok(request('POST','/platform/businesses/'+bid+'/plan-codes',admin,{'plan':'flowpass_solo','days':30,'reference':'PAGO-VERIFICADO-SPARE'}),201)
 ok(request('POST','/platform/businesses/'+bid+'/plan-codes/'+spare['id']+'/revoke',admin))
 assert request('POST','/businesses/'+bid+'/activate-plan',owner,{'code':spare['code']}).status_code==400
 history=ok(request('GET','/platform/console/businesses/'+bid,admin))
 assert any(code['status']=='revoked' for code in history['codes'])
 assert any(a['action']=='plan_code_revoked' for a in history['audit'])
 ok(request('POST','/businesses/'+bid+'/activate-plan',owner,{'code':issued['code']}))
 v=ok(request('GET','/platform/console/overview',admin))
 bx=next(x for x in v['businesses'] if x['id']==bid)
 assert bx['status']=='active' and bx['price_mxn']==547
 assert bx['employee_limit']==5 and bx['pending_codes']==0
 assert v['active_monthly_reference_mxn']==547
 assert any(a['action']=='commercial_plan_activated' for a in v['activity'])
 with server.connection() as db:
  db.execute("UPDATE commercial_licenses SET paid_until=? WHERE business_id=?",((datetime.now(timezone.utc)+timedelta(days=3)).isoformat(),bid))
 v=ok(request('GET','/platform/console/overview',admin))
 assert next(x for x in v['businesses'] if x['id']==bid)['status']=='expiring'
 ok(request('POST','/platform/businesses/'+bid+'/plan-license/revoke',admin))
 v=ok(request('GET','/platform/console/overview',admin))
 assert next(x for x in v['businesses'] if x['id']==bid)['status']=='revoked'
 assert v['active_monthly_reference_mxn']==0
 with server.connection() as db:
  db.execute("UPDATE businesses SET active=0 WHERE id=?",(bid,))
 v=ok(request('GET','/platform/console/overview',admin))
 assert next(x for x in v['businesses'] if x['id']==bid)['status']=='suspended'
 assert request('GET','/platform/console/businesses/'+bid,owner).status_code==403
 print('COMMERCIAL_CONSOLE_OK')
'''
def test_v027_console():
 with tempfile.TemporaryDirectory(prefix='kios-v027-') as temp:
  env={**os.environ,'MESA_DATA_DIR':temp,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  res=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=110)
  assert res.returncode==0,res.stdout+'\n'+res.stderr
  assert 'COMMERCIAL_CONSOLE_OK' in res.stdout
