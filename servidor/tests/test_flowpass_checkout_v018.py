"""Integration of multi-service charges and independent customer accounts."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r'''
import server
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
with TestClient(server.app) as c:
 def req(method,path,token=None,data=None):
  return c.request(method, '/api'+path, headers={'Authorization':'Bearer '+token} if token else {}, json=data)
 def ok(r,status=200):
  assert r.status_code==status,(r.status_code,r.text)
  return r.json()
 def signup(name,slug,email):
  return ok(req('POST','/register',data={'business_name':name,'slug':slug,'name':'Owner','email':email,'password':'PasswordStrong2026!!','template':'blank'}),201)
 a=signup('Barberia Rio','barberia-rio','rio@test.invalid')
 b=signup('Salon Sur','salon-sur','sur@test.invalid')
 admin=signup('Admin Licencias','admin-licencias','admin@test.invalid')
 with server.connection() as con:con.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@test.invalid'")
 bid=a['business_id'];token=a['token'];base=f'/flowpass/businesses/{bid}'
 expiry=(datetime.now(timezone.utc)+timedelta(days=20)).isoformat()
 ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',admin['token'],{'active':True,'paid_until':expiry,'payment_reference':'VALID-TEST-018'}))
 ok(req('PUT',f'/platform/businesses/{bid}',admin['token'],{'active':True,'subscription':'flowpass_only'}))
 ok(req('PUT',base+'/settings',token,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte','Barba','Peinado']}))
 fin=ok(req('GET',base+'/finance',token));items={s['name']:s for s in fin['services']}
 for name,price in [('Corte',30000),('Barba',15000),('Peinado',10000)]:
  ok(req('PUT',base+'/finance/services/'+items[name]['id'],token,{'name':name,'price_cents':price,'minutes':30}))
 person=ok(req('POST',base+'/finance/customers',token,{'name':'Mariana Sol'}),201)
 same_name=ok(req('POST',base+'/finance/customers',token,{'name':'Mariana Sol'}),201)
 assert person['id']!=same_name['id']
 assert req('GET',base+'/finance',b['token']).status_code==403
 ok(req('POST',base+'/finance/shift/open',token,{'opening_cents':12000}))
 join=ok(req('POST','/flowpass/public/barberia-rio/join',data={'service':'Corte','name':'Mariana Sol','client_key':'mariana-sun-2026-018'}),201)
 tid=join['ticket']['id']
 ok(req('POST',base+'/next',token,{}))
 ok(req('POST',base+'/tickets/'+tid+'/action',token,{'action':'start'}))
 payload={'service_id':items['Corte']['id'],'extra_service_ids':[items['Barba']['id'],items['Peinado']['id']],'discount_cents':5000,'tip_cents':3000,'ticket_id':tid,'customer_id':person['id'],'method':'cash','received_cents':60000,'client_key':'multi-charge-v018-00001'}
 assert req('POST',base+'/finance/charges',token,{**payload,'extra_service_ids':[items['Corte']['id']]}).status_code==422
 assert req('POST',base+'/finance/charges',token,{**payload,'extra_service_ids':[items['Barba']['id'],items['Barba']['id']]}).status_code==422
 assert req('POST',base+'/finance/charges',token,{**payload,'discount_cents':60000}).status_code==422
 assert req('POST',base+'/finance/charges',token,{**payload,'tip_cents':90000}).status_code==422
 assert req('POST',base+'/finance/charges',token,{**payload,'received_cents':52000}).status_code==422
 assert req('POST',base+'/finance/charges',token,{**payload,'customer_id':'nonexistent'}).status_code==404
 got=ok(req('POST',base+'/finance/charges',token,payload),201)
 assert not got['duplicate'] and got['sale']['amount_cents']==53000 and len(got['sale']['items'])==3,got
 assert got['sale']['subtotal_cents']==55000 and got['sale']['discount_cents']==5000 and got['sale']['tip_cents']==3000
 assert ok(req('POST',base+'/finance/charges',token,payload),201)['duplicate']
 assert req('POST',base+'/finance/charges',token,{**payload,'client_key':'new-charge-v018-00002'}).status_code==409
 final=ok(req('GET',base+'/finance',token))
 assert final['totals']['net_cents']==53000 and final['expected_cents']==65000
 assert len(final['sales'][0]['items'])==3
 people={x['id']:x for x in final['customers']}
 assert people[person['id']]['visits']==1 and people[person['id']]['spent_cents']==53000
 assert people[same_name['id']]['visits']==0
 assert req('GET',f'/businesses/{bid}/shift',token).status_code==403
 print('FLOWPASS_V018_OK')
'''

def test_multi_service_discount_tip_customer_history():
    with tempfile.TemporaryDirectory(prefix='flowpass-v018-') as folder:
        env={**os.environ,'MESA_DATA_DIR':folder,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
        result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=90)
        assert result.returncode==0,result.stdout+'\n'+result.stderr
        assert 'FLOWPASS_V018_OK' in result.stdout
