"""Launch regressions on actual API routes, using isolated data."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(code):
 with tempfile.TemporaryDirectory() as data:
  r=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'},capture_output=True,text=True,timeout=60)
  assert r.returncode==0,r.stdout+r.stderr

def test_extras_and_login_origin():
 run(r'''
from fastapi.testclient import TestClient
from server import app
with TestClient(app) as c:
 body={'business_name':'Security Test','slug':'security-test','name':'Owner','email':'owner@test.invalid','password':'SecurePassword!123'}
 assert c.post('/api/register',json=body,headers={'Origin':'https://evil.invalid'}).status_code==403
 a=c.post('/api/register',json=body).json();bid=a['business_id'];h={'Authorization':'Bearer '+a['token']}
 assert c.post('/api/login',json={'email':body['email'],'password':body['password']},headers={'Origin':'https://evil.invalid'}).status_code==403
 p={'name':'Coffee','category':'Drink','price_cents':5000,'extras':[{'name':'Milk','price_cents':100}]}
 pid=c.post(f'/api/businesses/{bid}/products',json=p,headers=h).json()['id']
 url=f'/api/businesses/{bid}/products/{pid}'
 for bad in ['x" autofocus onfocus="alert(1)', '<img src=x onerror=alert(1)>']:
  assert c.put(url,json={**p,'extras':[{'id':bad,'name':'Milk','price_cents':100}]},headers=h).status_code==422
 good={**p,'extras':[{'id':'safe-extra','name':'Milk','price_cents':100}]}
 assert c.put(url,json=good,headers=h).status_code==200
 assert c.put(url,json={**good,'extras':good['extras']*2},headers=h).status_code==422
 assert c.get(f'/api/businesses/{bid}/products',headers=h).json()['products'][0]['extras'][0]['id']=='safe-extra'
''')

def test_booking_retry_secret_and_concurrency():
 source=(ROOT/'tests/test_flowpass_public_booking_v020.py').read_text()
 scenario=source.split("SCENARIO=r'''",1)[1].split("'''",1)[0]
 scenario=scenario[:scenario.index(" receipt=ok(req('POST'")]+r'''
 payload['retry_secret']='a-secure-random-proof-for-this-test-1234567890'
 from concurrent.futures import ThreadPoolExecutor
 with ThreadPoolExecutor(max_workers=4) as pool:
  results=list(pool.map(lambda _:req('POST',path+'/reservations',data=payload),range(4)))
 receipts=[ok(r,201) for r in results]
 assert len({r['id'] for r in receipts})==1
 assert len({r['token'] for r in receipts})==1
 receipt=receipts[0]
 assert req('POST',path+'/reservations',data={**payload,'retry_secret':'b'*40}).status_code==409
 assert req('POST',path+'/reservations',data={**payload,'customer':'Changed Customer'}).status_code==409
 assert req('POST',path+'/reservations',data={k:v for k,v in payload.items() if k!='retry_secret'}).status_code==409
 headers={'X-Booking-Token':receipt['token']}
 assert req('GET',path+'/reservations/'+receipt['id'],headers=headers).status_code==200
 assert req('GET','/flowpass/public/booking-b/booking/reservations/'+receipt['id'],headers=headers).status_code==404
 ok(req('POST',path+'/reservations/'+receipt['id']+'/cancel',headers=headers))
 again=ok(req('POST',path+'/reservations',data=payload),201)
 assert again['id']==receipt['id'] and again['status']=='cancelled'
 with server.connection() as db:
  assert db.execute('SELECT count(*) FROM fp_appointments WHERE business_id=? AND public_client_key=?',(a['business_id'],payload['client_key'])).fetchone()[0]==1
'''
 run(scenario)
