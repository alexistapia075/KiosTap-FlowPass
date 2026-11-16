"""Staff breaks, leave, rescheduling, no-shows, public availability and tenancy."""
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
 def register(s):return ok(req('POST','/register',data={'business_name':s,'slug':s,'name':'Owner','email':s+'@test.invalid','password':'PasswordStrong2026!!','template':'blank'}),201)
 owner=register('staff21-a');other=register('staff21-b');admin=register('staff21-admin');bid=owner['business_id'];tok=owner['token'];base=f'/flowpass/businesses/{bid}'
 with server.connection() as db:db.execute('UPDATE users SET is_platform_admin=1 WHERE email=?',('staff21-admin@test.invalid',))
 until=(datetime.now(timezone.utc)+timedelta(days=30)).isoformat()
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',admin['token'],{'active':True,'paid_until':until,'payment_reference':'V021-TEST'}))
 ok(req('PUT',f'/platform/businesses/{bid}',admin['token'],{'active':True,'subscription':'flowpass_only'}))
 ok(req('PUT',base+'/settings',tok,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte']}))
 created=ok(req('POST',base+'/finance/services',tok,{'name':'Corte','minutes':30,'price_cents':25000}),201)
 service=next(x for x in ok(req('GET',base+'/finance',tok))['services'] if x['id']==created['id'])
 pid=ok(req('POST',base+'/appointments/professionals',tok,{'name':'Ana','days':[0,1,2,3,4,5,6],'opens':'09:00','closes':'20:00'}),201)['id']
 day=(datetime.now(ZoneInfo('America/Mexico_City'))+timedelta(days=2)).date().isoformat()
 days2=(datetime.now(ZoneInfo('America/Mexico_City'))+timedelta(days=3)).date().isoformat()
 path='/flowpass/public/staff21-a/booking'
 br=ok(req('POST',base+'/appointments/blocks',tok,{'professional_id':pid,'kind':'break','days':[0,1,2,3,4,5,6],'opens':'13:00','closes':'14:00','reason':'Almuerzo'}),201)
 assert req('POST',base+'/appointments/blocks',other['token'],{'professional_id':pid,'kind':'break','days':[1],'opens':'10:00','closes':'10:30'}).status_code==403
 avail=ok(req('GET',path+'/availability?day='+day+'&service_id='+service['id']+'&professional_id='+pid))['slots']
 assert '13:00' not in avail and '12:45' not in avail and '14:00' in avail
 pdata={'customer':'Pilar Vega','service_id':service['id'],'professional_id':pid,'day':day,'start_time':'13:00'}
 assert req('POST',base+'/appointments',tok,pdata).status_code==409
 assert req('POST',path+'/reservations',data={**pdata,'client_key':'v021-client-break-1001'}).status_code==409
 ap=ok(req('POST',base+'/appointments',tok,{**pdata,'start_time':'12:00'}),201)['id']
 assert req('POST',base+'/appointments/blocks',tok,{'professional_id':pid,'kind':'break','days':[0,1,2,3,4,5,6],'opens':'11:45','closes':'12:15'}).status_code==409
 assert req('POST',base+f'/appointments/{ap}/reschedule',tok,{'professional_id':pid,'day':day,'start_time':'13:15'}).status_code==409
 move=ok(req('POST',base+f'/appointments/{ap}/reschedule',tok,{'professional_id':pid,'day':day,'start_time':'15:00'}))
 assert move['time']=='15:00' and move['customer_notification_sent'] is False
 assert req('POST',base+f'/appointments/{ap}/action',tok,{'action':'no_show'}).status_code==409
 assert req('POST',base+f'/appointments/{ap}/reschedule',other['token'],{'professional_id':pid,'day':day,'start_time':'16:00'}).status_code==403
 absence=ok(req('POST',base+'/appointments/blocks',tok,{'professional_id':pid,'kind':'timeoff','first_day':days2,'last_day':days2,'reason':'Día libre'}),201)
 assert not ok(req('GET',path+'/availability?day='+days2+'&service_id='+service['id']+'&professional_id='+pid))['slots']
 assert req('POST',base+f'/appointments/{ap}/reschedule',tok,{'professional_id':pid,'day':days2,'start_time':'10:00'}).status_code==409
 assert req('DELETE',base+'/appointments/blocks/'+absence['id'],other['token']).status_code==403
 ok(req('DELETE',base+'/appointments/blocks/'+absence['id'],tok))
 assert '10:00' in ok(req('GET',path+'/availability?day='+days2+'&service_id='+service['id']+'&professional_id='+pid))['slots']
 # customer private receipt survives rescheduling by staff
 receipt=ok(req('POST',path+'/reservations',data={'customer':'Luz Ramos','service_id':service['id'],'professional_id':pid,'day':day,'start_time':'16:00','client_key':'v021-client-receipt-2001'}),201)
 ok(req('POST',base+'/appointments/'+receipt['id']+'/reschedule',tok,{'professional_id':pid,'day':day,'start_time':'17:00'}))
 got=ok(req('GET',path+'/reservations/'+receipt['id'],headers={'X-Booking-Token':receipt['token']}))
 assert got['time']=='17:00' and got['status']=='booked'
 # no-show updates appointment only after its start + grace period, no sale
 with server.connection() as db:
  new=(datetime.now(timezone.utc)-timedelta(minutes=45)); old=new+timedelta(minutes=30)
  db.execute('UPDATE fp_appointments SET start_utc=?,end_utc=? WHERE id=?',(new.isoformat(),old.isoformat(),ap))
 ok(req('POST',base+'/appointments/'+ap+'/action',tok,{'action':'no_show'}))
 assert req('POST',base+'/appointments/'+ap+'/action',tok,{'action':'no_show'}).status_code==409
 listing=ok(req('GET',base+'/appointments?day='+day,tok))
 assert any(a['id']==ap and a['status']=='no_show' for a in listing['appointments'])
 assert any(b['id']==br['id'] for b in listing['blocks'])
 print('FLOWPASS_STAFF_V021_OK')
'''
def test_staff_break_leave_move_no_show():
 with tempfile.TemporaryDirectory(prefix='flow21-') as tmp:
  env={**os.environ,'MESA_DATA_DIR':tmp,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,text=True,capture_output=True,timeout=90)
  assert result.returncode==0,result.stdout+'\n'+result.stderr
  assert 'FLOWPASS_STAFF_V021_OK' in result.stdout
