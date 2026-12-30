"""A checkout must charge precisely the service of an in-progress ticket, once.
Run against a fresh, isolated database and real FastAPI request handlers.
"""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
import server
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
with TestClient(server.app) as c:
 def req(m,p,token=None,data=None):
  return c.request(m,'/api'+p,headers={'Authorization':'Bearer '+token} if token else {},json=data)
 def ok(r,status=200):
  assert r.status_code==status,(r.status_code,r.text)
  return r.json()
 signup=lambda name,slug,email:ok(req('POST','/register',data={'business_name':name,'slug':slug,'name':'Owner','email':email,'password':'PasswordStrong2026!!','template':'blank'}),201)
 one=signup('Barberia Sol','barberia-sol','barber@test.invalid');two=signup('Salon Luna','salon-luna','luna@test.invalid');admin=signup('Admin Office','admin-office','admin@test.invalid')
 with server.connection() as con:con.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@test.invalid'")
 bid=one['business_id'];token=one['token'];at=admin['token']; base=f'/flowpass/businesses/{bid}'
 expiry=(datetime.now(timezone.utc)+timedelta(days=20)).isoformat()
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',at,{'active':True,'paid_until':expiry,'payment_reference':'VALID-2026-TEST'}))
 ok(req('PUT',f'/platform/businesses/{bid}',at,{'active':True,'subscription':'flowpass_only'}))
 ok(req('PUT',base+'/settings',token,{'enabled':True,'business_type':'barbershop','service_minutes':20,'stations':1,'services':['Corte de cabello','Barba y delineado']}))
 for name,price in [('Corte de cabello',25000),('Barba y delineado',18000)]:
  ok(req('POST',base+'/finance/services',token,{'name':name,'price_cents':price,'minutes':25}),201)
 data=ok(req('GET',base+'/finance',token));service=next(x for x in data['services'] if x['name']=='Corte de cabello')
 ok(req('POST',base+'/finance/shift/open',token,{'opening_cents':0}))
 res=ok(req('POST','/flowpass/public/barberia-sol/join',data={'service':'Corte de cabello','name':'Mariana','client_key':'visitor-mariana-2026'}),201)
 ticket=res['ticket']; tid=ticket['id']; assert ticket['status']=='waiting'
 board=ok(req('GET',base,token));assert board['active'][0]['paid'] is False
 ok(req('POST',base+'/next',token,{})); assert req('POST',base+'/finance/charges',token,{'service_id':service['id'],'ticket_id':tid,'customer':'Wrong','method':'cash','received_cents':25000,'client_key':'charge-called-2026xx'}).status_code==409
 ok(req('POST',base+'/tickets/'+tid+'/action',token,{'action':'start'}))
 byname={x['name']:x for x in ok(req('GET',base+'/finance',token))['services']}
 wrong={'service_id':byname['Barba y delineado']['id'],'ticket_id':tid,'customer':'Wrong','method':'cash','received_cents':50000,'client_key':'charge-wrong-2026xx'}
 assert req('POST',base+'/finance/charges',token,wrong).status_code==409
 right={**wrong,'service_id':byname['Corte de cabello']['id'],'client_key':'charge-correct-2026xx'}
 sale=ok(req('POST',base+'/finance/charges',token,right),201)['sale']; assert sale['amount_cents']==25000 and sale['customer']=='Mariana'
 assert ok(req('POST',base+'/finance/charges',token,right),201)['duplicate'] is True
 assert req('POST',base+'/finance/charges',token,{**right,'client_key':'charge-duplicate-2026xx'}).status_code==409
 assert req('POST',base+'/tickets/'+tid+'/action',token,{'action':'finish'}).status_code==409
 board=ok(req('GET',base,token));t=next(t for t in board['recent'] if t['id']==tid)
 assert t['paid'] is True and t['status']=='done'
 assert req('GET',base,two['token']).status_code==403
 assert req('GET',f'/businesses/{bid}/orders',token).status_code==403
 assert req('GET',f'/businesses/{bid}/shift',token).status_code==403
 assert ok(req('GET',base+'/finance',token))['totals']['net_cents']==25000
 assert board['served']==1 and not board['pending']
 # A completed, unpaid service must remain available beyond the 20 latest events.
 with server.connection() as con:
  for i in range(21):
   con.execute('INSERT INTO flowpass_tickets SELECT ?,business_id,day,?,service,name,?,?,token_hash,ip_hash,created_at,? FROM flowpass_tickets WHERE id=?',
     ('extra-'+str(i),i+100,'done' if i==0 else 'cancelled','test-'+str(i),(datetime.now(timezone.utc)+timedelta(seconds=i)).isoformat(),tid))
 board=ok(req('GET',base,token))
 assert board['served']==2 and len(board['recent'])==20
 assert all(t['id']!='extra-0' for t in board['recent'])
 assert [t['id'] for t in board['pending']]==['extra-0']
 print('FLOWPASS_TICKET_CHECKOUT_OK')
'''
def test_ticket_is_charged_once_and_completed():
 with tempfile.TemporaryDirectory(prefix='flowpass-ticket-') as folder:
  env={**os.environ,'MESA_DATA_DIR':folder,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=90)
  assert r.returncode==0,r.stdout+'\n'+r.stderr
  assert 'FLOWPASS_TICKET_CHECKOUT_OK' in r.stdout
