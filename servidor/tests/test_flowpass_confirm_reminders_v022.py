"""Confirmation by private receipt; manual reminder consent, tenancy and reset on move."""
import os,sys,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def req(method,path,token=None,data=None,headers=None):
  h=dict(headers or {})
  if token:h['Authorization']='Bearer '+token
  return c.request(method,'/api'+path,headers=h,json=data)
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 def reg(s):return ok(req('POST','/register',data={'business_name':s,'slug':s,'name':'Owner','email':s+'@test.invalid','password':'PasswordStrong2026!!','template':'blank'}),201)
 a=reg('remind22-a');b=reg('remind22-b');admin=reg('remind22-admin');bid=a['business_id'];base=f'/flowpass/businesses/{bid}';tok=a['token']
 with server.connection() as db:db.execute('UPDATE users SET is_platform_admin=1 WHERE email=?',('remind22-admin@test.invalid',))
 until=(datetime.now(timezone.utc)+timedelta(days=20)).isoformat()
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',admin['token'],{'active':True,'paid_until':until,'payment_reference':'V022'}))
 ok(req('PUT',f'/platform/businesses/{bid}',admin['token'],{'active':True,'subscription':'flowpass_only'}))
 ok(req('PUT',base+'/settings',tok,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':2,'services':['Corte']}))
 sid=ok(req('GET',base+'/finance',tok))['services'][0]['id']
 ok(req('PUT',base+'/finance/services/'+sid,tok,{'name':'Corte','minutes':30,'price_cents':25000}))
 pid=ok(req('POST',base+'/appointments/professionals',tok,{'name':'Sol','days':[0,1,2,3,4,5,6],'opens':'09:00','closes':'20:00'}),201)['id']
 day=(datetime.now(ZoneInfo('America/Mexico_City'))+timedelta(days=2)).date().isoformat()
 path='/flowpass/public/remind22-a/booking'
 payload={'customer':'Sofia Luna','service_id':sid,'professional_id':pid,'day':day,'start_time':'11:00','client_key':'flowpass-v022-idempotent-key-a','contact_phone':'+525512345678','reminder_consent':True}
 assert req('POST',path+'/reservations',data={**payload,'client_key':'flowpass-v022-no-consent-x','reminder_consent':False,'contact_phone':'bad-phone'}).status_code==422
 assert req('POST',path+'/reservations',data={**payload,'client_key':'flowpass-v022-no-phone-x','contact_phone':''}).status_code==422
 r=ok(req('POST',path+'/reservations',data=payload),201)
 aid=r['id'];heads={'X-Booking-Token':r['token']}
 assert r['confirmation_state']=='pending'
 assert req('POST',path+'/reservations/'+aid+'/confirm').status_code==404
 assert req('POST',path+'/reservations/'+aid+'/confirm',headers={'X-Booking-Token':'wrong'}).status_code==404
 assert req('GET',f'/flowpass/businesses/{bid}/appointments/reminders?day={day}',b['token']).status_code==403
 assert req('POST',f'/flowpass/businesses/{bid}/appointments/reminders/{aid}/mark',b['token'],{'action':'marked_sent'}).status_code==403
 conf=ok(req('POST',path+'/reservations/'+aid+'/confirm',headers=heads));assert conf['confirmation_state']=='confirmed'
 assert ok(req('POST',path+'/reservations/'+aid+'/confirm',headers=heads))['confirmation_state']=='confirmed'
 receipt=ok(req('GET',path+'/reservations/'+aid,headers=heads));assert receipt['confirmation_state']=='confirmed'
 summary=ok(req('GET',base+f'/appointments/reminders?day={day}',tok))
 assert summary['automatic_delivery_enabled'] is False
 row=next(x for x in summary['appointments'] if x['id']==aid)
 assert row['reminder_eligible'] and row['confirmation_state']=='confirmed' and row['contact_phone']=='+525512345678'
 marked=ok(req('POST',base+'/appointments/reminders/'+aid+'/mark',tok,{'action':'marked_sent'}));assert marked['reminder_marked_at'] and marked['delivery_verified'] is False
 assert ok(req('GET',base+f'/appointments/reminders?day={day}',tok))['appointments'][0]['reminder_marked_at']
 moved=ok(req('POST',base+'/appointments/'+aid+'/reschedule',tok,{'professional_id':pid,'day':day,'start_time':'12:00'}));assert moved['status']=='booked'
 updated=ok(req('GET',path+'/reservations/'+aid,headers=heads));assert updated['confirmation_state']=='pending' and updated['time']=='12:00'
 newsummary=ok(req('GET',base+f'/appointments/reminders?day={day}',tok))
 assert newsummary['appointments'][0]['reminder_marked_at'] is None
 ok(req('POST',path+'/reservations/'+aid+'/cancel',headers=heads))
 assert req('POST',path+'/reservations/'+aid+'/confirm',headers=heads).status_code==409
 assert req('POST',base+'/appointments/reminders/'+aid+'/mark',tok,{'action':'marked_sent'}).status_code==409
 # No outbound message sent, never expose secret receipt token in staff list.
 assert 'token' not in str(newsummary)
 print('FLOWPASS_V022_REMINDERS_OK')
'''
def test_flowpass_v022():
 with tempfile.TemporaryDirectory(prefix='fp-v022-') as tmp:
  env={**os.environ,'MESA_DATA_DIR':tmp,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,text=True,capture_output=True,timeout=120)
  assert p.returncode==0,p.stdout+'\n'+p.stderr
  assert 'FLOWPASS_V022_REMINDERS_OK' in p.stdout
