"""Private plan edit, snapshots, suspended sales, and tenant isolation."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def req(method,path,token=None,data=None):return c.request(method,path,json=data,headers={'Authorization':'Bearer '+token} if token else {})
 def good(r,code=200):assert r.status_code==code,(r.status_code,r.text);return r.json()
 def register(slug):return good(req('POST','/api/register',data={'business_name':'Negocio '+slug,'slug':slug,'name':'Propietaria','email':slug+'@example.invalid','password':'PruebaSegura1234!','template':'blank'}),201)
 a=register('uno-v30'); b=register('dos-v30'); admin=register('admin-v30')
 # La sesión cookie de v0.44 persistiría tras registrar el admin.
 # Limpiar la cookie asegura que el siguiente GET realmente carezca de autenticación.
 c.cookies.clear()
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin-v30@example.invalid'")
 own=a['token'];adm=admin['token'];bid=a['business_id'];other=b['token']
 assert c.get('/platform/plans').status_code==200
 assert req('GET','/api/platform/plans').status_code in (401,403)
 assert req('GET','/api/platform/plans',own).status_code==403
 assert req('PUT','/api/platform/plans/flowpass_negocio',own,{'price_mxn':350,'included_employees':3,'extra_price_mxn':50,'features':['Prueba'],'available':True,'revision':0,'reason':'Intento inválido'}).status_code==403
 before=good(req('GET','/api/platform/plans',adm))['plans']['flowpass_negocio'];assert before['revision']==0
 original=good(req('POST','/api/platform/businesses/'+bid+'/plan-codes',adm,{'plan':'flowpass_negocio','days':30,'extra_employees':2,'reference':'SIMULADO-v030'}),201)
 assert original['monthly_price_mxn']==450
 change={'price_mxn':450,'included_employees':4,'extra_price_mxn':75,'features':['Reservas y caja','Comisiones de personal'], 'available':True,'revision':0,'reason':'Actualizar los precios de prueba'}
 good(req('PUT','/api/platform/plans/flowpass_negocio',adm,change))
 assert req('PUT','/api/platform/plans/flowpass_negocio',adm,change).status_code==409
 change['revision']=1;change['available']=False
 good(req('PUT','/api/platform/plans/flowpass_negocio',adm,change))
 assert req('POST','/api/platform/businesses/'+bid+'/plan-codes',adm,{'plan':'flowpass_negocio','reference':'SUSPENDIDO-TEST'}).status_code==409
 # previously issued code still works, unchanged terms
 lic=good(req('POST','/api/businesses/'+bid+'/activate-plan',own,{'code':original['code']}))
 assert lic['total_mxn']==450 and lic['employee_limit']==5
 change['revision']=2;change['available']=True
 good(req('PUT','/api/platform/plans/flowpass_negocio',adm,change))
 new=good(req('POST','/api/platform/businesses/'+bid+'/plan-codes',adm,{'plan':'flowpass_negocio','extra_employees':2,'reference':'NUEVO-PAGO'}),201)
 assert new['monthly_price_mxn']==600
 assert good(req('GET','/api/businesses/'+bid+'/plan',own))['total_mxn']==450
 after=good(req('POST','/api/businesses/'+bid+'/activate-plan',own,{'code':new['code']}))
 assert after['employee_limit']==6 and after['total_mxn']==600
 assert req('GET','/api/platform/plans/history',other).status_code==403
 audit=good(req('GET','/api/platform/plans/history',adm))['history']
 assert len(audit)==3 and audit[0]['revision']==3
 current=good(req('GET','/api/plans/catalog'))['plans']['flowpass_negocio']
 assert current['price_mxn']==450 and current['included_employees']==4
 assert current['features']==['Reservas y caja','Comisiones de personal']
 # non-flowpass identity cannot suddenly gain FlowPass seats
 assert req('PUT','/api/platform/plans/kiostap_pro',adm,{'price_mxn':499,'included_employees':3,'extra_price_mxn':None,'features':['KiosTap Pro'],'available':True,'revision':0,'reason':'Cambio de producto'}).status_code==422
 with server.connection() as db:
  assert db.execute("SELECT COUNT(*) FROM commercial_codes WHERE business_id=?",(bid,)).fetchone()[0]==2
  assert db.execute("SELECT COUNT(*) FROM plan_catalog_history").fetchone()[0]==3
 print('PRIVATE_PLANS_V030_OK')
'''
def test_private_plan_management():
 with tempfile.TemporaryDirectory(prefix='kios-plans-v030-') as temp:
  env={**os.environ,'MESA_DATA_DIR':temp,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  res=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=125)
  assert res.returncode==0,res.stdout+'\n'+res.stderr
  assert 'PRIVATE_PLANS_V030_OK' in res.stdout
