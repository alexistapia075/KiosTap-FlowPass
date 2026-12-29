"""Citas multi-tenant, servicios vigentes, cruces de horario, check-in a fila QR."""
import os,sys,subprocess,tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def req(method,path,token=None,data=None):
  return c.request(method,'/api'+path,headers={'Authorization':'Bearer '+token} if token else {},json=data)
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 def register(slug):return ok(req('POST','/register',data={'business_name':slug,'slug':slug,'name':'Owner','email':slug+'@test.invalid','password':'PasswordStrong2026!!','template':'blank'}),201)
 owner=register('agenda-a');other=register('agenda-b');admin=register('agenda-admin')
 with server.connection() as db:db.execute('UPDATE users SET is_platform_admin=1 WHERE email=?',('agenda-admin@test.invalid',))
 bid=owner['business_id'];tok=owner['token'];base=f'/flowpass/businesses/{bid}'
 expire=(datetime.now(timezone.utc)+timedelta(days=15)).isoformat()
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',admin['token'],{'active':True,'paid_until':expire,'payment_reference':'V019-TEST'}))
 ok(req('PUT',f'/platform/businesses/{bid}',admin['token'],{'active':True,'subscription':'flowpass_only'}))
 assert req('GET',base+'/appointments',other['token']).status_code==403
 ok(req('PUT',base+'/settings',tok,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte']}))
 created=ok(req('POST',base+'/finance/services',tok,{'name':'Corte','minutes':30,'price_cents':30000}),201)
 service=next(x for x in ok(req('GET',base+'/finance',tok))['services'] if x['id']==created['id'])
 pid=ok(req('POST',base+'/appointments/professionals',tok,{'name':'Valeria','days':[0,1,2,3,4,5,6],'opens':'00:00','closes':'23:59','active':True}),201)['id']
 assert req('POST',base+'/appointments/professionals',tok,{'name':'Bad','days':[0,0],'opens':'09:00','closes':'19:00'}).status_code==422
 local=datetime.now(ZoneInfo('America/Mexico_City'))
 candidate=(local+timedelta(minutes=40)).replace(second=0,microsecond=0)
 # Both the 30-minute service and its 10-minute-offset overlap must fit before closing.
 closing=local.replace(hour=23,minute=59,second=0,microsecond=0)
 near=candidate+timedelta(minutes=40)<=closing
 if not near:candidate=(local+timedelta(days=1)).replace(hour=10,minute=0,second=0,microsecond=0)
 payload={'customer':'Ana Sol','service_id':service['id'],'professional_id':pid,'day':candidate.date().isoformat(),'start_time':candidate.strftime('%H:%M'),'note':'Corte clásico'}
 a=ok(req('POST',base+'/appointments',tok,payload),201)
 assert req('POST',base+'/appointments',tok,payload).status_code==409
 early=(candidate+timedelta(minutes=10));overlap={**payload,'start_time':early.strftime('%H:%M'),'day':early.date().isoformat()}
 assert req('POST',base+'/appointments',tok,overlap).status_code==409
 wrong={**payload,'professional_id':'missing'}
 assert req('POST',base+'/appointments',tok,wrong).status_code==422
 listing=ok(req('GET',base+'/appointments?day='+payload['day'],tok))
 assert len(listing['appointments'])==1 and listing['appointments'][0]['id']==a['id']
 assert req('POST',base+'/appointments/'+a['id']+'/action',other['token'],{'action':'cancel'}).status_code==403
 if near:
  r=ok(req('POST',base+'/appointments/'+a['id']+'/action',tok,{'action':'checkin'}))
  assert r['ticket']['name']=='Ana Sol' and r['ticket']['number']>0
  assert req('POST',base+'/appointments/'+a['id']+'/action',tok,{'action':'checkin'}).status_code==409
  called=ok(req('POST',base+'/next',tok,{}));assert called['ticket']['id']==r['ticket']['id']
  ok(req('POST',base+'/tickets/'+r['ticket']['id']+'/action',tok,{'action':'start'}))
  ok(req('POST',base+'/finance/shift/open',tok,{'opening_cents':0}))
  sale=ok(req('POST',base+'/finance/charges',tok,{'service_id':service['id'],'extra_service_ids':[],'discount_cents':0,'tip_cents':0,'ticket_id':r['ticket']['id'],'customer':'Ana Sol','method':'cash','received_cents':30000,'client_key':'appointment-sale-2026-001'}),201)
  assert sale['sale']['amount_cents']==30000
 else:
  ok(req('POST',base+'/appointments/'+a['id']+'/action',tok,{'action':'cancel'}))
  assert req('POST',base+'/appointments/'+a['id']+'/action',tok,{'action':'cancel'}).status_code==409
  ok(req('POST',base+'/appointments',tok,payload),201)
 print('FLOWPASS_V019_OK')
'''

def test_staff_schedule_overlap_queue_checkin_and_tenant_isolation():
 with tempfile.TemporaryDirectory(prefix='fp-v019-') as folder:
  env={**os.environ,'MESA_DATA_DIR':folder,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,text=True,capture_output=True,timeout=90)
  assert result.returncode==0,result.stdout+'\n'+result.stderr
  assert 'FLOWPASS_V019_OK' in result.stdout
