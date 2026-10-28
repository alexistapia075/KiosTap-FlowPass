"""V0.32: verified manual payments, tenant isolation, dossier and alerts."""
import os, sys, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
from datetime import datetime,timedelta,timezone
import server
with TestClient(server.app) as c:
 def call(m,path,t=None,j=None):return c.request(m,'/api'+path,json=j,headers={'Authorization':'Bearer '+t} if t else {})
 def good(r,code=200):assert r.status_code==code,(r.status_code,r.text);return r.json()
 def reg(slug):return good(call('POST','/register',j={'business_name':slug.title(),'slug':slug,'name':'Duena','email':slug+'@example.invalid','password':'ClaveSegura_123456!','template':'blank'}),201)
 a=reg('salonpilot'); b=reg('restopilot'); admin=reg('adminpilot')
 # Cookie sessions were added in v0.44. Clear the client cookie so this legacy test
 # actually exercises the intentionally unauthenticated requests below.
 c.cookies.clear()
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='adminpilot@example.invalid'")
 at=admin['token'];ut=a['token'];bid=a['business_id']
 assert call('GET','/platform/control/summary').status_code in (401,403)
 for p in ['/platform/control/summary','/platform/control/payments','/platform/control/alerts','/platform/control/businesses/'+bid+'/dossier']:
  assert call('GET',p,ut).status_code==403
 assert c.get('/platform/console').status_code==200
 assert c.get('/platform/licenses').status_code==200
 assert b'Business Control' in c.get('/platform/console').content
 sum0=good(call('GET','/platform/control/summary',at));assert sum0['received_total_cents']==0
 issue=good(call('POST','/platform/businesses/'+bid+'/plan-codes',at,{'plan':'flowpass_negocio','days':30,'reference':'ONLY-CODE-NOT-PAYMENT'}),201)
 assert good(call('GET','/platform/control/summary',at))['received_month_cents']==0
 good(call('POST','/businesses/'+bid+'/activate-plan',ut,{'code':issue['code']}))
 assert good(call('GET','/platform/control/summary',at))['received_total_cents']==0
 paid=datetime.now(timezone.utc).date().isoformat()
 data={'amount_cents':35000,'paid_on':paid,'method':'transferencia','reference':'BANCO-FOLIO-123','note':'Confirmado fuera de la app'}
 assert call('POST','/platform/control/businesses/'+bid+'/payments',ut,data).status_code==403
 x=good(call('POST','/platform/control/businesses/'+bid+'/payments',at,data),201)
 assert call('POST','/platform/control/businesses/'+bid+'/payments',at,{**data,'reference':'banco-folio-123'}).status_code==409
 assert call('POST','/platform/control/businesses/'+bid+'/payments',at,{**data,'reference':'OTRA','paid_on':'3000-01-01'}).status_code==422
 assert call('POST','/platform/control/businesses/'+bid+'/payments',at,{**data,'amount_cents':-1}).status_code==422
 paid2=good(call('GET','/platform/control/payments',at));assert len(paid2['payments'])==1
 sums=good(call('GET','/platform/control/summary',at));assert sums['received_total_cents']==35000 and sums['received_month_cents']==35000
 dossier=good(call('GET',f'/platform/control/businesses/{bid}/dossier',at))
 assert dossier['owner']['email']=='salonpilot@example.invalid'
 assert dossier['license']['plan']=='flowpass_negocio'
 assert len(dossier['payments'])==1 and dossier['payments'][0]['reference']=='BANCO-FOLIO-123'
 assert dossier['codes'][0]['status']=='used'
 assert 'code_hash' not in str(dossier)
 assert issue['code'] not in str(dossier)
 assert call('POST',f'/platform/control/businesses/{bid}/notes',ut,{'content':'Contrato enviado'}).status_code==403
 good(call('POST',f'/platform/control/businesses/{bid}/notes',at,{'content':'Contrato enviado y recibido'}),201)
 assert good(call('GET',f'/platform/control/businesses/{bid}/dossier',at))['notes'][0]['content']=='Contrato enviado y recibido'
 assert call('POST',f'/platform/control/payments/{x["id"]}/reverse',ut,{'reason':'Registro equivocado'}).status_code==403
 assert call('POST',f'/platform/control/payments/{x["id"]}/reverse',at,{'reason':'breve'}).status_code==422
 good(call('POST',f'/platform/control/payments/{x["id"]}/reverse',at,{'reason':'Duplicado comprobado en el banco'}))
 assert call('POST',f'/platform/control/payments/{x["id"]}/reverse',at,{'reason':'Duplicado nuevamente'}).status_code==409
 assert good(call('GET','/platform/control/summary',at))['received_total_cents']==0
 assert good(call('GET','/platform/control/payments',at))['payments'][0]['reversed_at']
 with server.connection() as db:
  db.execute('UPDATE commercial_licenses SET paid_until=? WHERE business_id=?',((datetime.now(timezone.utc)+timedelta(days=2)).isoformat(),bid))
 alerts=good(call('GET','/platform/control/alerts',at))['alerts']; expiring=next(r for r in alerts if r['kind']=='expiring' and r['business_id']==bid)
 assert call('POST','/platform/control/alerts/ack',ut,{'key':expiring['key']}).status_code==403
 good(call('POST','/platform/control/alerts/ack',at,{'key':expiring['key']}))
 assert next(r for r in good(call('GET','/platform/control/alerts',at))['alerts'] if r['key']==expiring['key'])['acknowledged']
 assert call('POST','/platform/control/alerts/ack',at,{'key':'inventada'}).status_code==404
 with server.connection() as db:
  db.execute('UPDATE commercial_licenses SET paid_until=? WHERE business_id=?',((datetime.now(timezone.utc)+timedelta(days=35)).isoformat(),bid))
 assert all(r['key']!=expiring['key'] for r in good(call('GET','/platform/control/alerts',at))['alerts'])
 assert call('GET','/platform/control/businesses/unknown/dossier',at).status_code==404
 print('BUSINESS_CONTROL_V032_OK')
'''
def test_business_control_v032():
 with tempfile.TemporaryDirectory(prefix='kios-v032-') as directory:
  env={**os.environ,'MESA_DATA_DIR':directory,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=125)
  assert r.returncode==0, r.stdout+'\n'+r.stderr
  assert 'BUSINESS_CONTROL_V032_OK' in r.stdout
