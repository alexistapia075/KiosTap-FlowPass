"""Welcome/activation integration with real FastAPI endpoints and isolated SQLite."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def r(method,path,token=None,body=None):
  return c.request(method,'/api'+path,json=body,headers={'Authorization':'Bearer '+token} if token else {})
 def ok(result,code=200):
  assert result.status_code==code,(result.status_code,result.text)
  return result.json()
 owner1=ok(r('POST','/register',body={'business_name':'Barberia','slug':'barberia-demo','name':'Luisa','email':'luisa@demo.invalid','password':'PasswordDemoBarberia124!','template':'blank'}),201)
 owner2=ok(r('POST','/register',body={'business_name':'Restaurante','slug':'restaurante-demo','name':'Luis','email':'luis@demo.invalid','password':'PasswordDemoRestaurant124!','template':'blank'}),201)
 admin=ok(r('POST','/register',body={'business_name':'Admin','slug':'admin-demo','name':'Administrador','email':'admin@demo.invalid','password':'PasswordDemoAdministrador124!','template':'blank'}),201)
 # La sesión cookie de v0.44 persistiría tras registrar el admin.
 # Limpiar la cookie asegura que el siguiente GET realmente carezca de autenticación.
 c.cookies.clear()
 bid=owner1['business_id'];aid=admin['token'];token=owner1['token']
 with server.connection() as con: con.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@demo.invalid'")
 assert r('GET','/businesses/'+bid+'/modules').status_code==401
 mod=ok(r('GET','/businesses/'+bid+'/modules',token))
 assert mod['orders']['enabled'] is True and mod['flowpass']['enabled'] is False
 assert r('GET','/businesses/'+bid+'/modules',owner2['token']).status_code==403
 # The administrator offers FlowPass-only to the barber, without changing the restaurant.
 ok(r('PUT','/platform/businesses/'+bid,aid,{'active':True,'subscription':'flowpass_only'}))
 mod=ok(r('GET','/businesses/'+bid+'/modules',token));assert mod['orders']['enabled'] is False
 assert r('GET','/businesses/'+bid+'/products',token).status_code==403
 assert r('GET','/businesses/'+bid+'/orders',token).status_code==403
 assert r('GET','/businesses/'+bid+'/shift',token).status_code==403
 assert r('GET','/businesses/'+bid+'/reports.xlsx',token).status_code==403
 assert r('GET','/public/barberia-demo').status_code==403
 assert r('GET','/public/barberia-demo/qr.png').status_code==403
 assert r('GET','/businesses/'+owner2['business_id']+'/products',owner2['token']).status_code==200
 # The owner receives a single-use license from the platform, then the UI status can update.
 generated=ok(r('POST','/platform/businesses/'+bid+'/activation-codes',aid,{'days':30,'reference':'PAGO-DOCUMENTADO-001'}),201)
 assert r('POST','/flowpass/businesses/'+bid+'/redeem-code',owner2['token'],{'code':generated['code']}).status_code==403
 assert ok(r('POST','/flowpass/businesses/'+bid+'/redeem-code',token,{'code':generated['code']}))['active'] is True
 mod=ok(r('GET','/businesses/'+bid+'/modules',token))
 assert mod['orders']['enabled'] is False and mod['flowpass']['enabled'] is True and mod['flowpass']['paid_until']
 assert r('GET','/flowpass/businesses/'+bid,token).status_code==200
 assert r('POST','/flowpass/businesses/'+bid+'/redeem-code',token,{'code':generated['code']}).status_code==400
 # FlowPass expiration is reflected on the welcome screen as locked.
 with server.connection() as con:
  con.execute("UPDATE feature_entitlements SET paid_until='2021-01-01T00:00:00+00:00' WHERE business_id=? AND feature='flowpass'",(bid,))
 mod=ok(r('GET','/businesses/'+bid+'/modules',token))
 assert mod['flowpass']['enabled'] is False and mod['flowpass']['status']=='expired'
 assert r('GET','/flowpass/businesses/'+bid,token).status_code==403
 print('WELCOME_MODULES_OK')
'''
def test_welcome_modules():
 with tempfile.TemporaryDirectory(prefix='kios-welcome-') as d:
  env={**os.environ,'MESA_DATA_DIR':d,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  done=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=75)
  assert done.returncode==0,done.stdout+'\n'+done.stderr
  assert 'WELCOME_MODULES_OK' in done.stdout
