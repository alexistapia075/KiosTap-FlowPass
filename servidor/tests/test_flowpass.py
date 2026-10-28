"""End-to-end FlowPass: tenants, roles, idempotency, capacity, public status, migration."""
import os, sys, tempfile, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
from datetime import datetime, timedelta, timezone
import server
with TestClient(server.app) as c:
 def req(method,path,token=None,data=None):
  headers={'Authorization':'Bearer '+token} if token else {}
  return c.request(method,'/api'+path,headers=headers,json=data)
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 one=ok(req('POST','/register',data={'business_name':'Barberia Azul','slug':'barberia-azul','name':'Propietaria Azul','email':'azul@test.invalid','password':'PasswordBarberiaUno123!','template':'blank'}),201)
 two=ok(req('POST','/register',data={'business_name':'Cafeteria Centro','slug':'cafeteria-centro','name':'Propietaria Centro','email':'centro@test.invalid','password':'PasswordBarberiaDos123!','template':'blank'}),201)
 bid=one['business_id']; owner=one['token']; other=two['token']
 base=f'/flowpass/businesses/{bid}'
 public='/flowpass/public/barberia-azul'
 # FlowPass is closed by default, even for KiosTap businesses that have trial access.
 assert req('GET',public).status_code==403
 assert req('GET',base,owner).status_code==403
 assert req('GET',base+'/license',owner).json()['active'] is False
 assert req('PUT',base+'/settings',owner,{'enabled':True,'business_type':'barbershop','service_minutes':18,'stations':1,'services':['Corte','Barba']}).status_code==403
 # Business owners cannot grant paid add-ons to themselves.
 next_month=(datetime.now(timezone.utc)+timedelta(days=30)).isoformat()
 requested={'active':True,'paid_until':next_month,'payment_reference':'TEST-RECIBO-2026-0001'}
 assert req('PUT','/platform/businesses/'+bid+'/flowpass-license',owner,requested).status_code==403
 # A separate platform account can grant a manually-verified entitlement.
 third=ok(req('POST','/register',data={'business_name':'Administracion','slug':'admin-internal','name':'Root Admin','email':'admin@test.invalid','password':'AdminPassword321!Ab','template':'blank'}),201)
 with server.connection() as con:con.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@test.invalid'")
 admin=third['token']
 assert req('PUT','/platform/businesses/'+bid+'/flowpass-license',admin,{'active':True,'payment_reference':'TEST-RECIBO-2026-0001'}).status_code==422
 assert req('PUT','/platform/businesses/'+bid+'/flowpass-license',admin,{'active':True,'paid_until':next_month,'payment_reference':'x'}).status_code==422
 assert ok(req('PUT','/platform/businesses/'+bid+'/flowpass-license',admin,requested))['active'] is True
 assert ok(req('GET',base+'/license',owner))['active'] is True
 assert req('GET','/flowpass/public/cafeteria-centro').status_code==403
 assert req('GET','/flowpass/public/admin-internal').status_code==403
 assert req('POST',public+'/join',data={'service':'Corte','client_key':'preconfig-key-123456'}).status_code==409
 config={'enabled':True,'business_type':'barbershop','service_minutes':18,'stations':1,'services':['Corte','Barba']}
 assert req('PUT',base+'/settings',other,config).status_code==403
 assert TestClient(server.app).put('/api'+base+'/settings',json=config).status_code==401  # v0.44: cliente anónimo sin cookie
 assert req('PUT',base+'/settings',owner,{**config,'services':['X','X']}).status_code==422
 ok(req('PUT',base+'/settings',owner,config))
 assert ok(req('GET',public))['settings']['services']==['Corte','Barba']
 staff=ok(req('POST',f'/businesses/{bid}/staff',owner,{'name':'Cajero Turnos','email':'cashier-queue@test.invalid','password':'CajaFlowPass456789!!','role':'cashier'}))
 cashier=ok(req('POST','/login',data={'email':'cashier-queue@test.invalid','password':'CajaFlowPass456789!!'}))['token']
 kitchen=ok(req('POST',f'/businesses/{bid}/staff',owner,{'name':'Cocina Turnos','email':'cook-queue@test.invalid','password':'CocinaFlowPass456789!!','role':'kitchen'}))
 cook=ok(req('POST','/login',data={'email':'cook-queue@test.invalid','password':'CocinaFlowPass456789!!'}))['token']
 assert req('GET',base,cook).status_code==403
 assert req('PUT',base+'/settings',cashier,config).status_code==403
 assert req('GET',base,other).status_code==403
 assert req('POST',public+'/join',data={'service':'Comida','client_key':'randompublicclient001'}).status_code==422
 a=ok(req('POST',public+'/join',data={'service':'Corte','name':'Pedro','client_key':'flowpass-first-key-001'}),201)
 b=ok(req('POST',public+'/join',data={'service':'Barba','name':'Luisa','client_key':'flowpass-second-key-002'}),201)
 assert a['ticket']['number']==1 and b['ticket']['number']==2
 assert a['ticket']['position']==1 and b['ticket']['position']==2
 assert req('POST',public+'/join',data={'service':'Corte','client_key':'flowpass-first-key-001'}).status_code==409
 assert req('POST',public+'/ticket',data={'ticket_id':a['ticket']['id'],'token':b['token']}).status_code==404
 assert req('POST','/flowpass/public/cafeteria-centro/ticket',data={'ticket_id':a['ticket']['id'],'token':a['token']}).status_code==403
 next1=ok(req('POST',base+'/next',cashier,{}))['ticket']
 assert next1['id']==a['ticket']['id'] and next1['status']=='called'
 assert req('POST',base+'/next',cashier,{}).status_code==409
 assert ok(req('POST',public+'/ticket',data={'ticket_id':a['ticket']['id'],'token':a['token']}))['ticket']['status']=='called'
 assert ok(req('POST',public+'/ticket',data={'ticket_id':b['ticket']['id'],'token':b['token']}))['ticket']['position']==1
 assert req('POST',base+'/tickets/'+next1['id']+'/action',cook,{'action':'start'}).status_code==403
 assert req('POST',base+'/tickets/'+next1['id']+'/action',cashier,{'action':'finish'}).status_code==409
 ok(req('POST',base+'/tickets/'+next1['id']+'/action',cashier,{'action':'start'}))
 ok(req('POST',base+'/tickets/'+next1['id']+'/action',cashier,{'action':'finish'}))
 next2=ok(req('POST',base+'/next',cashier,{}))['ticket']
 assert next2['id']==b['ticket']['id']
 ok(req('POST',base+'/tickets/'+next2['id']+'/action',owner,{'action':'absent'}))
 assert ok(req('GET',base,owner))['counts']['waiting']==0
 # Tenant 2 remains independent; QR endpoints serve a valid PNG.
 img=c.get('/api/flowpass/public/barberia-azul/qr.png')
 assert img.status_code==200 and img.content.startswith(b'\x89PNG\r\n')
 assert req('GET','/flowpass/public/cafeteria-centro').status_code==403
 assert c.get('/flowpass-panel').status_code==200
 assert c.get('/flowpass/barberia-azul').status_code==200
 assert c.get('/').status_code==200
 assert req('POST',public+'/join',data={'service':'Corte','client_key':'queue-third-key-003'}).status_code==201
 # Revoke mid-session: neither QR, public join, ticket status, nor owner actions work.
 assert ok(req('PUT','/platform/businesses/'+bid+'/flowpass-license',admin,{'active':False}))['status']=='revoked'
 assert req('GET',public).status_code==403
 assert req('POST',public+'/join',data={'service':'Corte','client_key':'afterrevoke-key-1234'}).status_code==403
 assert req('GET',public+'/qr.png').status_code==403
 assert req('POST',public+'/ticket',data={'ticket_id':a['ticket']['id'],'token':a['token']}).status_code==403
 assert req('GET',base,owner).status_code==403
 assert req('POST',base+'/next',cashier,{}).status_code==403
 assert req('PUT',base+'/settings',owner,config).status_code==403
 assert ok(req('GET',base+'/license',owner))['active'] is False
 # A different non-subscribed business is not affected; admin can reactivate only this one.
 assert ok(req('PUT','/platform/businesses/'+bid+'/flowpass-license',admin,requested))['active'] is True
 # Expiry is checked at request-time, even if a setting remains enabled.
 with server.connection() as con:con.execute("UPDATE feature_entitlements SET paid_until=? WHERE business_id=? AND feature='flowpass'",((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(),bid))
 assert req('GET',base,owner).status_code==403
 assert ok(req('GET',base+'/license',owner))['status']=='expired'
 ok(req('PUT','/platform/businesses/'+bid+'/flowpass-license',admin,requested))
 ok(req('PUT',base+'/settings',owner,{**config,'enabled':False}))
 assert req('POST',public+'/join',data={'service':'Corte','client_key':'queue-fourth-key-004'}).status_code==409
 print('FLOWPASS_OK')
'''

def test_flowpass_end_to_end():
 with tempfile.TemporaryDirectory(prefix='flowpass-e2e-') as d:
  env={**os.environ,'MESA_DATA_DIR':d,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=60)
  assert r.returncode==0,r.stdout+'\n'+r.stderr
  assert 'FLOWPASS_OK' in r.stdout
