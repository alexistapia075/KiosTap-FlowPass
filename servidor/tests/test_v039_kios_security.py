"""Integration: KiosTap independent seats and role gates, preserving historic accounts."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def req(m,p,token=None,data=None):
  return c.request(m,'/api'+p,json=data,headers={'Authorization':'Bearer '+token} if token else {})
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 def signup(name,slug,email):
  return ok(req('POST','/register',data={'business_name':name,'slug':slug,'name':'Dueño','email':email,'password':'DueñoDePrueba12345!','template':'blank'}),201)
 owner_b=signup('Restaurante Uno','resto-uno','owner1@example.invalid')
 admin_b=signup('Plataforma','admin-v39','admin39@example.invalid')
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin39@example.invalid'")
 bid=owner_b['business_id'];owner=owner_b['token'];adm=admin_b['token']
 def activate(plan):
  code=ok(req('POST',f'/platform/businesses/{bid}/plan-codes',adm,{'plan':plan,'days':30,'reference':'COBRO-COMPROBADO-TEST'}),201)['code']
  return ok(req('POST',f'/businesses/{bid}/activate-plan',owner,{'code':code}))
 def staff(email,role='cashier'):
  return req('POST',f'/businesses/{bid}/staff',owner,{'name':'Personal','email':email,'password':'EmpleadoTest123456!','role':role})
 def login(email):return ok(req('POST','/login',data={'email':email,'password':'EmpleadoTest123456!'}))['token']
 initial=activate('kiostap_esencial')
 assert initial['kiosk_employee_limit']==2,initial
 x=ok(staff('cajero39@example.invalid'))
 y=ok(staff('cocina39@example.invalid','kitchen'))
 cashier=login('cajero39@example.invalid'); kitchen=login('cocina39@example.invalid')
 assert staff('tercero39@example.invalid').status_code==409
 assert req('GET',f'/businesses/{bid}/products',cashier).status_code==200
 assert req('GET',f'/businesses/{bid}/orders',cashier).status_code==200
 assert req('GET',f'/businesses/{bid}/staff',cashier).status_code==403
 assert req('GET',f'/businesses/{bid}/audit',cashier).status_code==403
 assert req('GET',f'/businesses/{bid}/reports',cashier).status_code==403
 assert req('GET',f'/businesses/{bid}/reports.xlsx',cashier).status_code==403
 assert req('POST',f'/businesses/{bid}/shift/movement',cashier,{'kind':'out','amount_cents':100,'note':'retiro manual'}).status_code==403
 assert req('POST',f'/businesses/{bid}/staff',cashier,{'name':'XX','email':'x@example.invalid','password':'EmpleadoTest123456!','role':'cashier'}).status_code==403
 assert req('POST',f'/businesses/{bid}/products',cashier,{'name':'Taco','category':'Comida','price_cents':2500}).status_code==403
 assert req('GET',f'/businesses/{bid}/reports',owner).status_code==200
 assert req('GET',f'/businesses/{bid}/orders',kitchen).status_code==200
 pro=activate('kiostap_pro')
 assert pro['kiosk_employee_limit']==6,pro
 third=ok(staff('tercero39@example.invalid'))
 third_token=login('tercero39@example.invalid')
 assert req('GET',f'/businesses/{bid}/products',third_token).status_code==200
 down=activate('kiostap_esencial')
 assert down['kiosk_employee_limit']==2 and down['kiosk_active_employees']==2,down
 assert req('GET',f'/businesses/{bid}/products',third_token).status_code==403
 assert not server.websocket_authorized(third_token,bid)
 with server.connection() as db:
  assert db.execute('SELECT COUNT(*) FROM memberships WHERE business_id=?',(bid,)).fetchone()[0]==4
  assert db.execute('SELECT COUNT(*) FROM kiosk_staff_seats WHERE business_id=? AND suspended_plan=1',(bid,)).fetchone()[0]>=1
 up=activate('kiostap_pro')
 assert up['kiosk_active_employees']==3,up
 assert req('GET',f'/businesses/{bid}/products',third_token).status_code==200
 assert server.websocket_authorized(third_token,bid)
 with server.connection() as db:db.execute("UPDATE commercial_licenses SET paid_until='2020-01-01T00:00:00+00:00' WHERE business_id=?",(bid,))
 assert staff('vencida39@example.invalid').status_code==403
 print('KIOS39_OK')
'''
def test_roles_and_seats():
 with tempfile.TemporaryDirectory(prefix='kios-v39-') as p:
  env={**os.environ,'MESA_DATA_DIR':p,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  run=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
  assert run.returncode==0,run.stdout+'\n'+run.stderr
  assert 'KIOS39_OK' in run.stdout
