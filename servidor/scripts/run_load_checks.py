"""Bounded HTTP load against temporary synthetic data; never production."""
from pathlib import Path
import asyncio, collections, json, os, socket, subprocess, sys, tempfile, time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
async def exercise(url,bid,token,pid):
 import httpx
 sem=asyncio.Semaphore(8)
 samples=[];statuses=collections.Counter();ids=[]
 async with httpx.AsyncClient(base_url=url,trust_env=False,timeout=30) as client:
  async def request(i):
   async with sem:
    start=time.perf_counter()
    if i<24:
     response=await client.post('/api/businesses/'+bid+'/orders',headers={'Authorization':'Bearer '+token},json={'client_key':f'load-test-unique-{i:08d}','expected_total_cents':1000,'lines':[{'product_id':pid,'quantity':1}]})
     if response.status_code==200:ids.append(response.json()['order']['id'])
    else:response=await client.get('/api/public/load-check')
    samples.append((time.perf_counter()-start)*1000);statuses[str(response.status_code)]+=1
  started=time.perf_counter();await asyncio.gather(*(request(i) for i in range(144)));elapsed=time.perf_counter()-started
 ordered=sorted(samples)
 result={'scope':'localhost synthetic data, not Render capacity','requests':len(samples),'concurrency':8,'elapsed_seconds':round(elapsed,3),'requests_per_second':round(len(samples)/elapsed,2),'p50_ms':round(ordered[len(ordered)//2],2),'p95_ms':round(ordered[int(len(ordered)*.95)],2),'max_ms':round(max(samples),2),'statuses':dict(statuses),'unique_orders_created':len(set(ids))}
 assert statuses=={'200':144},result
 assert len(ids)==len(set(ids))==24,result
 return result
with tempfile.TemporaryDirectory(prefix='kiostap-load-') as directory:
 os.environ.update(MESA_DATA_DIR=directory,MESA_PRODUCTION='0',MESA_ENABLE_DAILY_BACKUPS='0',MESA_LEGACY_BEARER_AUTH='1')
 from fastapi.testclient import TestClient
 import server
 with TestClient(server.app) as c:
  r=c.post('/api/register',json={'business_name':'Load synthetic test','slug':'load-check','name':'Owner','email':'load@test.invalid','password':'LoadTestPassword123!','template':'blank'});assert r.status_code in (200,201),r.status_code
  a=r.json();bid=a['business_id'];token=a['token']
  r=c.post('/api/businesses/'+bid+'/products',headers={'Authorization':'Bearer '+token},json={'name':'Synthetic product','category':'Test','price_cents':1000});assert r.status_code in (200,201),r.status_code
  pid=r.json()['id']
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
   else:raise RuntimeError('Server failed to start')
   result=asyncio.run(exercise(url,bid,token,pid))
   with server.connection() as db:
    assert db.execute('SELECT count(*) FROM orders WHERE business_id=?',(bid,)).fetchone()[0]==24
    assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
   result['database_integrity']='ok';print(json.dumps(result,indent=2))
  finally:
   service.terminate()
   try:service.wait(timeout=10)
   except subprocess.TimeoutExpired:service.kill();service.wait()
