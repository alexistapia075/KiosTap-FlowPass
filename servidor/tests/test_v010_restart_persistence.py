"""Ejecuta dos procesos distintos para comprobar conservación de empresa y pedido."""
import os, sys, json, tempfile, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHASE1 = '''
from fastapi.testclient import TestClient
from server import app
import json, os
with TestClient(app) as c:
 r=c.post('/api/register',json={'business_name':'Café Duradero','slug':'cafe-duradero','name':'Persona Dueña','email':'owner@test.invalid','password':'PasswordDePrueba2026!','template':'cafe'})
 assert r.status_code==201,r.text
 b=r.json();h={'Authorization':'Bearer '+b['token']};bid=b['business_id']
 pr=c.get('/api/businesses/'+bid+'/products',headers=h).json()['products'][0]
 order=c.post('/api/businesses/'+bid+'/orders',json={'client_key':'persist-check-order-2026-1001','lines':[{'product_id':pr['id'],'quantity':2}]},headers=h)
 assert order.status_code==200,order.text
 print(json.dumps({'bid':bid,'id':order.json()['order']['id']}))
'''
PHASE2 = '''
from fastapi.testclient import TestClient
from server import app
import json, os
with TestClient(app) as c:
 token=c.post('/api/login',json={'email':'owner@test.invalid','password':'PasswordDePrueba2026!'}).json()['token']
 h={'Authorization':'Bearer '+token}
 bid=c.get('/api/me',headers=h).json()['businesses'][0]['id']
 assert bid==os.environ['TEST_BID']
 orders=c.get('/api/businesses/'+bid+'/orders',headers=h).json()['orders']
 assert any(x['id']==os.environ['TEST_ORDER'] for x in orders),orders
 print('OK: negocio, cuenta, catálogo y pedido recuperados después del reinicio')
'''

def run(phase,env):
    result=subprocess.run([sys.executable,'-c',phase],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=35)
    if result.returncode:
        raise AssertionError(result.stdout+'\n'+result.stderr)
    return result.stdout.strip()


def test_survives_restart():
    with tempfile.TemporaryDirectory(prefix='mesa-restart-') as p:
        env={**os.environ,'MESA_DATA_DIR':p,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
        ids=json.loads(run(PHASE1,env).splitlines()[-1])
        env.update({'TEST_BID':ids['bid'],'TEST_ORDER':ids['id']})
        out=run(PHASE2,env)
        assert 'OK: negocio' in out
