"""KiosTap v0.40: retiring accounts without deleting historical data or reusing seats."""
import os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def req(m,url,token=None,data=None):
  return c.request(m,'/api'+url,json=data,headers={'Authorization':'Bearer '+token} if token else {})
 def good(resp,code=200):
  assert resp.status_code==code,(resp.status_code,resp.text)
  return resp.json()
 def signup(name,slug,email):
  return good(req('POST','/register',data={'business_name':name,'slug':slug,'name':'Propietario','email':email,'password':'CuentaPropietaria12345!'}),201)
 biz=signup('Negocio piloto','negocio-v040','propv40@example.invalid')
 administrator=signup('Central','central-v040','adminv40@example.invalid')
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='adminv40@example.invalid'")
 bid=biz['business_id'];owner=biz['token'];admin=administrator['token']
 code=good(req('POST',f'/platform/businesses/{bid}/plan-codes',admin,{'plan':'kiostap_esencial','days':30,'reference':'VERIFICACION-PILOTO-4000'}),201)['code']
 plan=good(req('POST',f'/businesses/{bid}/activate-plan',owner,{'code':code}))
 assert plan['kiosk_employee_limit']==2
 def staff(email):
  return req('POST',f'/businesses/{bid}/staff',owner,{'name':'Empleado de prueba','email':email,'password':'EmpleadoClave12345!','role':'cashier'})
 first=good(staff('first40@example.invalid'))['id']
 second=good(staff('second40@example.invalid'))['id']
 user_token=good(req('POST','/login',data={'email':'first40@example.invalid','password':'EmpleadoClave12345!'}))['token']
 assert staff('third40@example.invalid').status_code==409
 roster=good(req('GET',f'/businesses/{bid}/staff',owner))['staff']
 assert len([x for x in roster if x['kiosk_seat_enabled'] and x['role']!='owner'])==2
 assert req('POST',f'/businesses/{bid}/staff/{first}/archive',user_token).status_code==403
 owner_id=next(x['id'] for x in roster if x['role']=='owner')
 assert req('POST',f'/businesses/{bid}/staff/{owner_id}/archive',owner).status_code==403
 good(req('POST',f'/businesses/{bid}/staff/{first}/archive',owner))
 assert req('GET',f'/businesses/{bid}/orders',user_token).status_code in (401,403)
 after=good(req('GET',f'/businesses/{bid}/staff',owner))['staff']
 first_info=next(x for x in after if x['id']==first)
 assert first_info['archived']==1 and first_info['active']==0 and not first_info['kiosk_seat_enabled']
 third=good(staff('third40@example.invalid'))['id']
 assert req('POST',f'/businesses/{bid}/staff/{first}/reactivate',owner).status_code==409
 good(req('POST',f'/businesses/{bid}/staff/{first}/restore',owner))
 restored=next(x for x in good(req('GET',f'/businesses/{bid}/staff',owner))['staff'] if x['id']==first)
 assert restored['archived']==0 and restored['active']==0
 assert req('POST',f'/businesses/{bid}/staff/{first}/reactivate',owner).status_code==409
 good(req('POST',f'/businesses/{bid}/kiosk-seats/{second}/disable',owner))
 good(req('POST',f'/businesses/{bid}/staff/{first}/reactivate',owner))
 after=next(x for x in good(req('GET',f'/businesses/{bid}/staff',owner))['staff'] if x['id']==first)
 assert after['active']==1 and after['kiosk_seat_enabled']==1
 assert req('POST',f'/businesses/{bid}/kiosk-seats/{second}/enable',owner).status_code==409
 with server.connection() as db:
  events=[x['action'] for x in db.execute('SELECT action FROM audit WHERE business_id=?',(bid,))]
  assert 'staff_archived' in events and 'staff_restored_inactive' in events
  assert db.execute('SELECT COUNT(*) FROM memberships WHERE business_id=?',(bid,)).fetchone()[0]==4
 print('STAFF_V040_OK')
'''
def test_staff_archive_permissions_and_seats():
 with tempfile.TemporaryDirectory(prefix='kios-v040-') as directory:
  env={**os.environ,'MESA_DATA_DIR':directory,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  res=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
  assert res.returncode==0,res.stdout+'\n'+res.stderr
  assert 'STAFF_V040_OK' in res.stdout
