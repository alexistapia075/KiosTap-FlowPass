"""Isolated local browser smoke. Requires Node/playwright and installed Chromium."""
from pathlib import Path
import os,sys,tempfile,subprocess,time,socket
from datetime import datetime,timedelta,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
with tempfile.TemporaryDirectory(prefix='kiostap-browser-') as directory:
 os.environ.update(MESA_DATA_DIR=directory,MESA_PRODUCTION='0',MESA_ENABLE_DAILY_BACKUPS='0',MESA_LEGACY_BEARER_AUTH='1')
 from fastapi.testclient import TestClient
 import server
 with TestClient(server.app) as client:
  def api(method,path,body=None):
   r=client.request(method,'/api'+path,json=body,headers={'Authorization':'Bearer '+token} if 'token' in globals() else {})
   assert r.status_code<300,(r.status_code,r.text)
   return r.json()
  a=api('POST','/register',{'business_name':'Prueba automatizada','slug':'browser-ops','name':'Owner','email':'browser-ops@test.invalid','password':'BrowserTestPassword123!','template':'blank'})
  token=a['token'];bid=a['business_id'];base='/businesses/'+bid
  table=api('POST',base+'/tables',{'name':'Mesa prueba','seats':4})['id']
  product=api('POST',base+'/products',{'name':'Café de prueba','category':'Bebidas','price_cents':1234})['id']
  ing=api('POST',base+'/inventory/ingredients',{'name':'Porción café prueba','unit':'porción','stock_milli':10000,'cost_per_unit_cents':100})['id']
  api('PUT',base+'/inventory/products/'+product+'/recipe',{'ingredients':[{'ingredient_id':ing,'quantity_milli':1000}]})
  api('POST',base+'/orders',{'client_key':'browser-test-order-00001','table_id':table,'lines':[{'product_id':product,'quantity':4}]})
  with server.connection() as db:db.execute('UPDATE users SET is_platform_admin=1')
  api('PUT','/platform/businesses/'+bid+'/flowpass-license',{'active':True,'paid_until':(datetime.now(timezone.utc)+timedelta(days=30)).isoformat(),'payment_reference':'AUTOMATED-TEST'})
  fp='/flowpass/businesses/'+bid
  api('PUT',fp+'/settings',{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte']})
  svc=api('GET',fp+'/finance')['services'][0]
  api('PUT',fp+'/finance/services/'+svc['id'],{'name':'Corte','minutes':30,'price_cents':30000})
  api('POST',fp+'/appointments/professionals',{'name':'Profesional prueba','days':list(range(7)),'opens':'09:00','closes':'19:00','active':True})
  with server.connection() as db:db.execute('UPDATE users SET is_platform_admin=0')
 with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
 with tempfile.TemporaryFile(mode='w+') as log:
  service=subprocess.Popen([sys.executable,'-m','uvicorn','server:app','--host','127.0.0.1','--port',str(port)],cwd=ROOT,env=os.environ,stdout=log,stderr=log)
  try:
   import httpx
   url=f'http://127.0.0.1:{port}'
   for _ in range(100):
    try:
     if httpx.get(url+'/api/health',trust_env=False).status_code==200:break
    except httpx.TransportError:pass
    time.sleep(.1)
   else:raise RuntimeError('Local server did not start')
   r=subprocess.run(['node',str(ROOT/'browser_tests/operations.cjs')],cwd=ROOT,env={**os.environ,'TEST_BASE':url,'TEST_BUSINESS':bid,'TEST_TABLE':table},timeout=150)
   if r.returncode:raise SystemExit(r.returncode)
   with server.connection() as db:
    assert db.execute('SELECT count(*) FROM fp_appointments WHERE business_id=?',(bid,)).fetchone()[0]==1,'Booking duplicated'
   print('Browser recovery created exactly one FlowPass appointment.')
  finally:
   service.terminate()
   try:service.wait(timeout=10)
   except subprocess.TimeoutExpired:service.kill();service.wait()
