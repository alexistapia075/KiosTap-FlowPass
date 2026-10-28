"""Isolated integration tests for one-time FlowPass activation codes."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r'''
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as client:
 def req(method,path,token=None,body=None):
  return client.request(method,'/api'+path,json=body,headers={'Authorization':'Bearer '+token} if token else {})
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 a=ok(req('POST','/register',body={'business_name':'Barberia M','slug':'barberia-m','name':'Mario','email':'mario@test.invalid','password':'PasswordBarberiaUno123!','template':'blank'}),201)
 b=ok(req('POST','/register',body={'business_name':'Salon B','slug':'salon-b','name':'Maria','email':'maria@test.invalid','password':'PasswordBarberiaDos123!','template':'blank'}),201)
 adm=ok(req('POST','/register',body={'business_name':'Admin Test','slug':'admin-codes','name':'Admin','email':'admin@test.invalid','password':'AdminPassword321!Ab','template':'blank'}),201)
 with server.connection() as con:con.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@test.invalid'")
 admin=adm['token'];bid=a['business_id'];owner=a['token'];other=b['token']
 root='/platform/businesses/'+bid+'/activation-codes'
 target='/flowpass/businesses/'+bid
 assert req('POST',root,owner,{'days':30,'reference':'VENTA-0001'}).status_code==403
 assert req('POST',root,admin,{'days':5,'reference':'VENTA-0001'}).status_code==422
 assert req('POST',root,admin,{'days':30,'reference':'x'}).status_code==422
 assert req('POST',root,admin,{'days':30,'reference':'     '}).status_code==422
 license=ok(req('GET',target+'/license',owner));assert license['active'] is False
 issued=ok(req('POST',root,admin,{'days':30,'reference':'VENTA-0001'}),201)
 code=issued['code'];assert code.startswith('KT-FP-') and len(code)==33
 assert code not in str(ok(req('GET',root,admin)))
 assert req('GET',root,owner).status_code==403
 with server.connection() as con:
  code_row=con.execute('SELECT * FROM activation_codes WHERE id=?',(issued['id'],)).fetchone()
  assert code_row and code not in str(dict(code_row))
 assert req('POST','/flowpass/businesses/'+b['business_id']+'/redeem-code',other,{'code':code}).status_code==400
 assert req('POST',target+'/redeem-code',other,{'code':code}).status_code==403
 assert req('POST',target+'/redeem-code',owner,{'code':'abc'}).status_code==422
 assert req('POST',target+'/redeem-code',owner,{'code':'KT-FP-AAAAAA-AAAAAA-AAAAAA-AAAAAA'}).status_code==400
 result=ok(req('POST',target+'/redeem-code',owner,{'code':code.replace('-','').lower()}))
 assert result['days_added']==30 and result['active']
 expiry=datetime.fromisoformat(result['paid_until']);assert timedelta(days=29,hours=23)<expiry-datetime.now(timezone.utc)<timedelta(days=31)
 assert ok(req('GET',target+'/license',owner))['active'] is True
 assert req('POST',target+'/redeem-code',owner,{'code':code}).status_code==400
 assert req('POST','/flowpass/businesses/'+b['business_id']+'/redeem-code',other,{'code':code}).status_code==400
 assert req('POST',root+'/'+issued['id']+'/revoke',admin).status_code==409
 second=ok(req('POST',root,admin,{'days':90,'reference':'VENTA-0002'}),201)
 next_lic=ok(req('POST',target+'/redeem-code',owner,{'code':second['code']}))
 assert next_lic['days_added']==90
 assert abs((datetime.fromisoformat(next_lic['paid_until'])-expiry).total_seconds()-90*86400)<3
 third=ok(req('POST',root,admin,{'days':365,'reference':'VENTA-0003'}),201)
 assert ok(req('POST',root+'/'+third['id']+'/revoke',admin))['ok']
 assert req('POST',target+'/redeem-code',owner,{'code':third['code']}).status_code==400
 assert ok(req('GET',root,admin))['codes'][0]['status']=='revoked'
 assert req('GET','/flowpass/public/salon-b').status_code==403
 pending=ok(req('POST',root,admin,{'days':30,'reference':'VENTA-PENDIENTE-0005'}),201)
 # explicit admin revocation of the entitlement closes flowpass even if previously paid
 assert ok(req('PUT','/platform/businesses/'+bid+'/flowpass-license',admin,{'active':False}))['active'] is False
 assert req('POST',target+'/redeem-code',owner,{'code':pending['code']}).status_code==400
 assert req('GET',target,owner).status_code==403
 assert req('GET','/flowpass/public/barberia-m').status_code==403
 # Can redeem a new code after revocation; no stacking on the revoked license.
 fourth=ok(req('POST',root,admin,{'days':30,'reference':'VENTA-0004'}),201)
 fourth_result=ok(req('POST',target+'/redeem-code',owner,{'code':fourth['code']}))
 assert timedelta(days=29)<datetime.fromisoformat(fourth_result['paid_until'])-datetime.now(timezone.utc)<timedelta(days=31)
 print('CODES_OK')
'''

def test_activation_codes_end_to_end():
 with tempfile.TemporaryDirectory(prefix='flowpass-codes-') as d:
  env={**os.environ,'MESA_DATA_DIR':d,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=80)
  assert r.returncode==0,r.stdout+'\n'+r.stderr
  assert 'CODES_OK' in r.stdout
