"""v0.41 platform dashboard sees accurate company users without leaking secrets."""
import os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as client:
 def call(method,uri,token=None,payload=None):
  return client.request(method,'/api'+uri,json=payload,headers={'Authorization':'Bearer '+token} if token else {})
 def ok(resp,code=200):
  assert resp.status_code==code,(resp.status_code,resp.text)
  return resp.json()
 def register(name,slug,email):
  return ok(call('POST','/register',payload={'business_name':name,'slug':slug,'name':'Dueña','email':email,'password':'PasswordStrong2026!!','template':'blank'}),201)
 x=register('Restaurante Real','restaurante-real','real@example.invalid')
 y=register('Barberia Real','barberia-real','barber@example.invalid')
 a=register('Admin General','admin-general','super@example.invalid')
 bid=x['business_id'];other=y['business_id'];own=x['token'];other_token=y['token'];admin=a['token']
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='super@example.invalid'")
 assert call('GET','/platform/console/overview',own).status_code==403
 assert call('GET',f'/platform/console/businesses/{bid}',other_token).status_code==403
 assert call('GET','/platform/console/activity',own).status_code==403
 issued=ok(call('POST',f'/platform/businesses/{bid}/plan-codes',admin,{'plan':'kiostap_esencial','days':30,'reference':'REFERENCIA-PILOTO-41000'}),201)
 ok(call('POST',f'/businesses/{bid}/activate-plan',own,{'code':issued['code']}))
 def staff(email,role):
  return ok(call('POST',f'/businesses/{bid}/staff',own,{'name':email.split('@')[0],'email':email,'password':'EmpleadoClave2026!!','role':role}))['id']
 first=staff('caja041@example.invalid','cashier')
 second=staff('cocina041@example.invalid','kitchen')
 assert call('POST',f'/businesses/{bid}/staff',own,{'name':'Tercero','email':'tercero041@example.invalid','password':'EmpleadoClave2026!!','role':'cashier'}).status_code==409
 ov=ok(call('GET','/platform/console/overview',admin))
 b=next(x for x in ov['businesses'] if x['id']==bid)
 assert b['team']['total_accounts']==3 and b['team']['active_accounts']==3,b
 assert b['team']['owners']==1 and b['team']['cashiers']==1 and b['team']['kitchen']==1,b
 assert b['kiosk_seats_used']==2 and b['kiosk_employee_limit']==2,b
 assert b['employee_limit'] is None and b['team']['flowpass_used']==0,b
 assert b['team']['retired_accounts']==0
 assert ov['team_totals']['active_accounts']==5,ov['team_totals']
 details=ok(call('GET',f'/platform/console/businesses/{bid}',admin))
 assert len(details['team']['people'])==3
 assert {u['role'] for u in details['team']['people']}=={'owner','cashier','kitchen'}
 assert 'password' not in str(details) and 'token' not in str(details).lower()
 assert issued['code'] not in str(details)
 ok(call('POST',f'/businesses/{bid}/staff/{first}/archive',own))
 ov=ok(call('GET','/platform/console/overview',admin))
 b=next(x for x in ov['businesses'] if x['id']==bid)
 assert b['team']['active_accounts']==2 and b['team']['retired_accounts']==1
 assert b['kiosk_seats_used']==1
 detail=ok(call('GET',f'/platform/console/businesses/{bid}',admin))
 assert any(p['retired'] and p['name']=='caja041' and not p['kiosk_seat'] for p in detail['team']['people'])
 assert all(p['email']!='barber@example.invalid' for p in detail['team']['people'])
 assert call('GET','/platform/console/activity',other_token).status_code==403
 events=ok(call('GET','/platform/console/activity',admin))['events']
 assert any(e['action']=='staff_archived' for e in events)
 assert all('details' not in e and 'code_hash' not in e for e in events)
 print('BUSINESS_STAFF_V041_OK')
'''
def test_v041_business_control_staff_and_audit():
 with tempfile.TemporaryDirectory(prefix='kios-v041-') as d:
  env={**os.environ,'MESA_DATA_DIR':d,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  res=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=100)
  assert res.returncode==0,res.stdout+'\n'+res.stderr
  assert 'BUSINESS_STAFF_V041_OK' in res.stdout
