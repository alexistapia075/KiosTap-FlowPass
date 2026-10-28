"""Piloto multi-sesión, renovación, downgrade y caducidad sin usar un servidor externo."""
import os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

SCENARIO=r'''
from datetime import datetime,timezone,timedelta
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as alice_device, TestClient(server.app) as staff_device:
 def api(client,method,path,token=None,body=None):
  return client.request(method,'/api'+path,json=body,headers={'Authorization':'Bearer '+token} if token else {})
 def result(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 def register(name,slug,email):
  return result(api(alice_device,'POST','/register',body={'business_name':name,'slug':slug,'name':'Dueño',
    'email':email,'password':'Piloto_Seguro_123456!','template':'blank'}),201)
 a=register('Barbería Demo','pilotbarber','ownerbarber@example.invalid')
 b=register('Restaurante Demo','pilotresto','ownerresto@example.invalid')
 adm=register('Administración Demo','pilotadmin','adminpilot@example.invalid')
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='adminpilot@example.invalid'")
 bid=a['business_id'];kid=b['business_id'];owner=a['token'];owner_rest=b['token'];admin=adm['token']
 def issue(bid,plan,extra=0,days=30):
  return result(api(alice_device,'POST','/platform/businesses/'+bid+'/plan-codes',admin,
      {'plan':plan,'days':days,'extra_employees':extra,'reference':'SIMULACION-PAGO-NO-REAL'}),201)
 def activate(bid,token,issued):
  return result(api(staff_device,'POST','/businesses/'+bid+'/activate-plan',token,{'code':issued['code']}))
 flow=issue(bid,'flowpass_solo');kios=issue(kid,'kiostap_esencial')
 assert api(alice_device,'GET',f'/flowpass/businesses/{bid}/finance',owner).status_code==403
 assert api(alice_device,'POST',f'/businesses/{kid}/activate-plan',owner_rest,{'code':flow['code']}).status_code==400
 activate(bid,owner,flow);activate(kid,owner_rest,kios)
 assert api(alice_device,'POST',f'/businesses/{bid}/activate-plan',owner,{'code':flow['code']}).status_code==400
 assert result(api(alice_device,'GET',f'/businesses/{bid}/plan',owner))['employee_limit']==1
 assert api(alice_device,'GET',f'/businesses/{bid}/products',owner).status_code==403
 assert api(staff_device,'GET',f'/businesses/{kid}/products',owner_rest).status_code==200
 assert api(staff_device,'GET',f'/flowpass/businesses/{kid}/finance',owner_rest).status_code==403
 result(api(alice_device,'POST',f'/businesses/{bid}/staff',owner,{'name':'Cajera',
    'email':'cajera@example.invalid','password':'Clave_Cajera_123456!','role':'cashier','assign_flowpass':True}))
 assert api(alice_device,'POST',f'/businesses/{bid}/staff',owner,{'name':'Otra',
    'email':'otra@example.invalid','password':'Clave_Cajera_123456!','role':'cashier','assign_flowpass':True}).status_code==409
 staff_token=result(api(staff_device,'POST','/login',body={'email':'cajera@example.invalid','password':'Clave_Cajera_123456!'}))['token']
 assert result(api(staff_device,'GET',f'/flowpass/businesses/{bid}/finance',staff_token))
 assert api(staff_device,'GET',f'/flowpass/businesses/{kid}/finance',staff_token).status_code==403
 with server.connection() as db:
  n_before=db.execute('SELECT COUNT(*) FROM memberships WHERE business_id=?',(bid,)).fetchone()[0]
  paid_before=db.execute('SELECT paid_until FROM commercial_licenses WHERE business_id=?',(bid,)).fetchone()[0]
 upgrade=issue(bid,'flowpass_negocio',2,30);up=activate(bid,owner,upgrade)
 assert up['employee_limit']==5 and up['total_mxn']==450
 assert datetime.fromisoformat(up['paid_until'])>datetime.fromisoformat(paid_before)
 # additional team with no deletion on downgrade
 for i in range(2,5):
  result(api(alice_device,'POST',f'/businesses/{bid}/staff',owner,{'name':f'Empleado {i}',
    'email':f'staff{i}@example.invalid','password':'Clave_Cajera_123456!','role':'cashier','assign_flowpass':True}))
 count_before=result(api(alice_device,'GET',f'/businesses/{bid}/flowpass-seats',owner))['staff']
 down=issue(bid,'flowpass_solo');state=activate(bid,owner,down)
 assert state['employee_limit']==1 and state['active_employees']==1
 count_after=result(api(alice_device,'GET',f'/businesses/{bid}/flowpass-seats',owner))['staff']
 assert len(count_after)==len(count_before) and len(count_after)>n_before
 assert sum(x['seat_enabled'] for x in count_after)==1
 with server.connection() as db:db.execute("UPDATE commercial_licenses SET paid_until='2020-01-01T00:00:00+00:00' WHERE business_id=?",(bid,))
 assert api(alice_device,'GET',f'/flowpass/businesses/{bid}/finance',owner).status_code==403
 assert result(api(alice_device,'GET',f'/businesses/{bid}/plan',owner))['status']=='expired'
 renewed=issue(bid,'flowpass_negocio');status=activate(bid,owner,renewed)
 assert status['enabled'] and status['employee_limit']==3
 assert result(api(staff_device,'GET',f'/businesses/{bid}/plan',staff_token))['enabled']
 assert api(alice_device,'GET','/platform/console/overview',owner).status_code==403
 assert result(api(alice_device,'GET','/platform/console/overview',admin))['total_businesses']==3
 assert api(alice_device,'GET','/api-does-not-exist').status_code==404
 assert alice_device.get('/piloto').status_code==200
 assert alice_device.get('/platform/console').status_code==200
 assert alice_device.get('/planes').status_code==200
 assert alice_device.get('/').status_code==200
 print('PILOTO_COMERCIAL_V028_OK')
'''
def test_piloto_multi_sesion_planes_y_vencimiento():
  with tempfile.TemporaryDirectory(prefix='kios-v028-') as temp:
    env={**os.environ,'MESA_DATA_DIR':temp,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
    res=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=130)
    assert res.returncode==0,res.stdout+'\n'+res.stderr
    assert 'PILOTO_COMERCIAL_V028_OK' in res.stdout
