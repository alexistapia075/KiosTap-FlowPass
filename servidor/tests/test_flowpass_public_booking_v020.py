"""End-to-end public booking: licence, slot collisions, receipt access, cancellation, tenant separation."""
import os, sys, tempfile, subprocess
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
 def register(slug):
  return ok(req('POST','/register',data={'business_name':slug,'slug':slug,'name':'Owner','email':slug+'@test.invalid','password':'PasswordStrong2026!!','template':'blank'}),201)
 a=register('booking-a');b=register('booking-b');plat=register('booking-platform')
 with server.connection() as db:db.execute('UPDATE users SET is_platform_admin=1 WHERE email=?',('booking-platform@test.invalid',))
 until=(datetime.now(timezone.utc)+timedelta(days=22)).isoformat()
 for x in (a,b):
  bid=x['business_id']
  ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',plat['token'],{'active':True,'paid_until':until,'payment_reference':'V020-TEST'}))
  ok(req('PUT',f'/platform/businesses/{bid}',plat['token'],{'active':True,'subscription':'flowpass_only'}))
  base=f'/flowpass/businesses/{bid}'
  ok(req('PUT',base+'/settings',x['token'],{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':2,'services':['Corte']}))
  created=ok(req('POST',base+'/finance/services',x['token'],{'name':'Corte','minutes':30,'price_cents':35000}),201)
  service=next(x for x in ok(req('GET',base+'/finance',x['token']))['services'] if x['id']==created['id'])
  pro=ok(req('POST',base+'/appointments/professionals',x['token'],{'name':'Valeria','days':[0,1,2,3,4,5,6],'opens':'09:00','closes':'19:00','active':True}),201)
  x['service_id']=service['id'];x['pro_id']=pro['id']
 day=(datetime.now(ZoneInfo('America/Mexico_City'))+timedelta(days=2)).date().isoformat()
 path='/flowpass/public/booking-a/booking'
 catalog=ok(req('GET',path+'/catalog'))
 assert catalog['business']['slug']=='booking-a' and len(catalog['services'])==1 and len(catalog['professionals'])==1
 av=ok(req('GET',path+'/availability?day='+day+'&service_id='+a['service_id']+'&professional_id='+a['pro_id']))
 assert '10:00' in av['slots']
 payload={'customer':'Ana Sol','service_id':a['service_id'],'professional_id':a['pro_id'],'day':day,'start_time':'10:00','client_key':'client-booking-a-2026-abc'}
 receipt=ok(req('POST',path+'/reservations',data=payload),201)
 assert receipt['service']=='Corte' and receipt['time']=='10:00' and len(receipt['token'])>=40
 assert req('POST',path+'/reservations',data=payload).status_code==409
 assert req('POST',path+'/reservations',data={**payload,'client_key':'client-booking-a-second'}).status_code==409
 av=ok(req('GET',path+'/availability?day='+day+'&service_id='+a['service_id']+'&professional_id='+a['pro_id']))
 assert '10:00' not in av['slots'] and '10:15' not in av['slots'] and '10:30' in av['slots']
 assert req('GET',path+'/reservations/'+receipt['id']).status_code==404
 headers={'X-Booking-Token':receipt['token']}
 assert req('GET',path+'/reservations/'+receipt['id'],headers={'X-Booking-Token':'wrong'}).status_code==404
 own=ok(req('GET',path+'/reservations/'+receipt['id'],headers=headers))
 assert own['customer']=='Ana Sol' and own['status']=='booked'
 assert req('GET','/flowpass/public/booking-b/booking/reservations/'+receipt['id'],headers=headers).status_code==404
 listing=ok(req('GET',f'/flowpass/businesses/{a["business_id"]}/appointments?day='+day,a['token']))
 assert any(v['id']==receipt['id'] and v['customer']=='Ana Sol' for v in listing['appointments'])
 ok(req('POST',path+'/reservations/'+receipt['id']+'/cancel',headers=headers))
 assert ok(req('GET',path+'/reservations/'+receipt['id'],headers=headers))['status']=='cancelled'
 assert req('POST',path+'/reservations/'+receipt['id']+'/cancel',headers=headers).status_code==409
 after=ok(req('GET',path+'/availability?day='+day+'&service_id='+a['service_id']+'&professional_id='+a['pro_id']))
 assert '10:00' in after['slots']
 assert req('POST',path+'/reservations',data={**payload,'client_key':'client-booking-a-new'}).status_code==201
 # An expired licence does not allow public reservations or availability browsing.
 ok(req('PUT',f'/platform/businesses/{a["business_id"]}/flowpass-license',plat['token'],{'active':False,'paid_until':until,'payment_reference':'V020-REVOKE'}))
 assert req('GET',path+'/catalog').status_code==403
 assert req('POST',path+'/reservations',data={**payload,'client_key':'client-booking-a-late'}).status_code==403
 print('FLOWPASS_V020_BOOKING_OK')
'''

def test_public_booking_security_and_lifecycle():
 with tempfile.TemporaryDirectory(prefix='fp-v020-') as tmp:
  env={**os.environ,'MESA_DATA_DIR':tmp,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,text=True,capture_output=True,timeout=120)
  assert result.returncode==0,result.stdout+'\n'+result.stderr
  assert 'FLOWPASS_V020_BOOKING_OK' in result.stdout
