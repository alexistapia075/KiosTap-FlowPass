"""FlowPass V37: separate queue reasons from billable services; safe edit and disable."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
from datetime import datetime,timedelta,timezone
from uuid import uuid4
from fastapi.testclient import TestClient
import server

with TestClient(server.app) as c:
 def req(method,path,token=None,data=None):
  return c.request(method,'/api'+path,
      headers={'Authorization':'Bearer '+token} if token else {},json=data)
 def ok(r,status=200):
  assert r.status_code==status,(r.status_code,r.text)
  return r.json()
 def register(slug):
  return ok(req('POST','/register',data={
      'business_name':slug,'slug':slug,'name':'Owner',
      'email':slug+'@test.invalid','password':'PasswordStrong2026!!',
      'template':'blank'}),201)
 own=register('catalog-v37-a')
 other=register('catalog-v37-b')
 plat=register('catalog-v37-platform')
 with server.connection() as db:
  db.execute("UPDATE users SET is_platform_admin=1 WHERE email='catalog-v37-platform@test.invalid'")
 bid=own['business_id'];tok=own['token']
 base=f'/flowpass/businesses/{bid}'
 until=(datetime.now(timezone.utc)+timedelta(days=30)).isoformat()
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',plat['token'],
   {'active':True,'paid_until':until,'payment_reference':'CATALOG-V37-TEST'}))
 ok(req('PUT',f'/platform/businesses/{bid}',plat['token'],
   {'active':True,'subscription':'flowpass_only'}))
 assert ok(req('GET',base+'/finance',tok))['services']==[]
 with server.connection() as db:
  count=db.execute('SELECT COUNT(*) FROM fp_services WHERE business_id=?',(bid,)).fetchone()[0]
  assert count==0,'Reading the queue must not seed unpaid services'
  # An old, implicitly created queue placeholder must not be shown as billable.
  db.execute('INSERT INTO fp_services(id,business_id,name,price_cents,minutes) VALUES(?,?,?,?,?)',
             (str(uuid4()),bid,'Atención general',0,15))
 assert ok(req('GET',base+'/finance',tok))['services']==[]
 assert req('POST',base+'/finance/services',tok,{
    'name':'Atención general','price_cents':10000,'minutes':15}).status_code==422
 assert req('POST',base+'/finance/services',other['token'],{
    'name':'Corte','price_cents':30000,'minutes':30}).status_code==403
 ok(req('PUT',base+'/settings',tok,{
    'enabled':True,'business_type':'barbershop','service_minutes':30,
    'stations':1,'services':['Atención general']}))
 for name,price in [('Corte',30000),('Barba',15000)]:
  ok(req('POST',base+'/finance/services',tok,{
    'name':name,'price_cents':price,'minutes':30}),201)
 f=ok(req('GET',base+'/finance',tok))
 assert {x['name'] for x in f['services']}=={'Corte','Barba'}
 corte=next(x for x in f['services'] if x['name']=='Corte')
 assert req('PUT',base+'/finance/services/'+corte['id'],other['token'],{
    'name':'Corte nuevo','price_cents':35000,'minutes':35}).status_code==403
 assert req('PUT',base+'/finance/services/'+corte['id'],tok,{
    'name':'Barba','price_cents':35000,'minutes':35}).status_code==409
 ok(req('PUT',base+'/finance/services/'+corte['id'],tok,{
    'name':'Corte premium','price_cents':35000,'minutes':40}))
 f=ok(req('GET',base+'/finance',tok))
 assert next(x for x in f['services'] if x['id']==corte['id'])['name']=='Corte premium'
 assert 'Corte premium' in ok(req('GET',base,tok))['settings']['services']
 assert 'Corte' not in ok(req('GET',base,tok))['settings']['services']
 public=ok(req('GET','/flowpass/public/catalog-v37-a/booking/catalog'))
 assert {s['name'] for s in public['services']}=={'Corte premium','Barba'}
 # A live queue ticket prevents renaming or removal without warning.
 ticket=ok(req('POST','/flowpass/public/catalog-v37-a/join',data={
    'service':'Corte premium','name':'Cliente','client_key':'v37-queue-client-unique'}),201)['ticket']
 assert req('DELETE',base+'/finance/services/'+corte['id'],tok).status_code==409
 assert req('PUT',base+'/finance/services/'+corte['id'],tok,{
    'name':'Corte de lujo','price_cents':35000,'minutes':40}).status_code==409
 ok(req('POST',base+'/tickets/'+ticket['id']+'/action',tok,{'action':'cancel'}))
 ok(req('POST',base+'/finance/shift/open',tok,{'opening_cents':0}))
 sale=ok(req('POST',base+'/finance/charges',tok,{
    'service_id':corte['id'],'customer':'Ana','method':'cash',
    'received_cents':35000,'client_key':'catalog-v37-sale-unique-001'}),201)['sale']
 assert sale['service_name']=='Corte premium'
 assert req('DELETE',base+'/finance/services/'+corte['id'],other['token']).status_code==403
 ok(req('DELETE',base+'/finance/services/'+corte['id'],tok))
 after=ok(req('GET',base+'/finance',tok))
 assert {x['name'] for x in after['services']}=={'Barba'}
 assert any(s['id']==sale['id'] and s['service_name']=='Corte premium' for s in after['sales'])
 assert req('DELETE',base+'/finance/services/'+corte['id'],tok).status_code==404
 assert req('POST',base+'/finance/charges',tok,{
    'service_id':corte['id'],'customer':'Nuevo','method':'cash',
    'received_cents':35000,'client_key':'catalog-v37-disabled-001'}).status_code in (404,409,422)
 # Reactivating a removed name reuses the catalog identifier, not historical sales.
 revived=ok(req('POST',base+'/finance/services',tok,{
    'name':'Corte premium','price_cents':40000,'minutes':45}),201)
 assert revived['id']==corte['id']
 assert next(s for s in ok(req('GET',base+'/finance',tok))['services'] if s['id']==corte['id'])['price_cents']==40000
 print('FLOWPASS_SERVICE_CATALOG_V37_OK')
"""

def test_service_catalog_crud_and_queue_separation():
 with tempfile.TemporaryDirectory(prefix='flowpass-v37-catalog-') as directory:
  env={**os.environ,'MESA_DATA_DIR':directory,
       'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  done=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
       capture_output=True,text=True,timeout=120)
  assert done.returncode==0,done.stdout+'\n'+done.stderr
  assert 'FLOWPASS_SERVICE_CATALOG_V37_OK' in done.stdout
