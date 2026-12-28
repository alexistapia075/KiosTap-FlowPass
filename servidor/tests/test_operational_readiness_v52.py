"""V52: QR waiter approval, cash invariants and print access.
Tests operate only on an isolated temporary SQLite database.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r"""
from fastapi.testclient import TestClient
import server

with TestClient(server.app) as client:
 def req(method,path,token=None,data=None):
  headers={'Authorization':'Bearer '+token} if token else {}
  return client.request(method,'/api'+path,headers=headers,json=data)
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 def register(slug):
  return ok(req('POST','/register',data={
   'business_name':slug.title(),'slug':slug,'name':'Owner',
   'email':slug+'@sample.invalid','password':'SecurePassword123!','template':'blank'
  }),201)
 a=register('qr-upgrade-a')
 b=register('qr-upgrade-b')
 owner=a['token']; bid=a['business_id']; path='/businesses/'+bid
 other=b['token']
 assert ok(req('GET',path+'/qr-settings',owner))['qr_mode']=='pay_first'
 assert req('GET',path+'/qr-settings').status_code in (401,403)
 assert req('PUT',path+'/qr-settings',other,{'qr_mode':'staff_approval'}).status_code==403
 assert req('PUT',path+'/qr-settings',owner,{'qr_mode':'automatically_prepare'}).status_code==422
 table=ok(req('POST',path+'/tables',owner,{'name':'Mesa Terraza','seats':4}),201)['id']
 product=ok(req('POST',path+'/products',owner,{'name':'Platillo','category':'Alimentos','price_cents':9500}),201)['id']
 other_product=ok(req('POST','/businesses/'+b['business_id']+'/products',other,{
  'name':'Another product','category':'Alimentos','price_cents':1000}),201)['id']
 def new_public(key,table_id=None,mode='here'):
  payload={'client_key':key,'mode':mode,'lines':[{'product_id':product,'quantity':1}]}
  if table_id:payload['table_id']=table_id
  return ok(guest.post('/api/public/qr-upgrade-a/orders',json=payload),201)
 # Default behavior remains pay-first for existing tenants, even with a table.
 with TestClient(server.app) as guest:
  assert ok(guest.get('/api/public/qr-upgrade-a'))['business']['qr_mode']=='pay_first'
  original=new_public('original-public-qr-v52',table)
  assert original['order']['qr_mode']=='pay_first'
  assert original['order']['kitchen_stage'] is None
  assert original['order']['status']=='pending'
  assert req('GET',path+'/orders/'+original['order']['id']+'/print-preview',other).status_code==403
  assert req('GET',path+'/orders/'+original['order']['id']+'/print-preview').status_code in (401,403)
  kitchen=ok(req('GET',path+'/orders/'+original['order']['id']+'/print-preview?kind=kitchen',owner))
  assert kitchen['ticket']['kind']=='kitchen'
  assert kitchen['ticket']['items'][0]['name']=='Platillo'
  assert 'tracking_hash' not in str(kitchen)
  assert 'client_key' not in str(kitchen)
  assert 'token' not in str(kitchen)
  assert client.get('/imprimir').status_code==200
  assert 'No es una factura CFDI' in client.get('/imprimir').text
  # Preference is owner-only and audited, and does not rewrite existing orders.
  ok(req('PUT',path+'/qr-settings',owner,{'qr_mode':'staff_approval'}))
  assert ok(req('GET',path+'/qr-settings',owner))['qr_mode']=='staff_approval'
  assert ok(guest.get('/api/public/qr-upgrade-a'))['business']['qr_mode']=='staff_approval'
  assert ok(req('GET',path+'/orders',owner))['orders'][0]['qr_mode'] == 'pay_first'
  # Staff approval mode applies ONLY to table QR orders.
  new=new_public('approved-public-qr-v52',table)
  oid=new['order']['id']
  assert new['order']['qr_mode']=='staff_approval'
  assert new['order']['status']=='pending'
  assert new['order']['kitchen_stage'] is None
  assert new_public('approved-public-qr-v52',table)['order']['id']==oid
  walkin=new_public('takeout-public-qr-v52',None,'takeout')
  assert walkin['order']['qr_mode']=='pay_first'
  assert walkin['order']['status']=='pending'
  # Public page never places orders directly in kitchen, even in staff approval mode.
  assert req('POST',path+'/orders/'+oid+'/kitchen',data={
   'client_key':'guest-try-prep-v52','expected_revision':0,'stage':'preparing'
  }).status_code in (401,403)
  with server.connection() as db:
   assert db.execute('SELECT COUNT(*) FROM cash_events WHERE business_id=?',(bid,)).fetchone()[0] == 0
  # Employee roles and permissions govern authorization.
  waiter_id=ok(req('POST',path+'/staff',owner,{
   'name':'Waiter','email':'waiter-qr-v52@sample.invalid',
   'password':'SecurePassword123!','role':'waiter'}))['id']
  kitchen_id=ok(req('POST',path+'/staff',owner,{
   'name':'Kitchen','email':'kitchen-qr-v52@sample.invalid',
   'password':'SecurePassword123!','role':'kitchen'}))['id']
  cashier_id=ok(req('POST',path+'/staff',owner,{
   'name':'Cashier','email':'cashier-qr-v52@sample.invalid',
   'password':'SecurePassword123!','role':'cashier'}))['id']
  def log(email):
   return ok(req('POST','/login',data={'email':email,'password':'SecurePassword123!'}))['token']
  waiter=log('waiter-qr-v52@sample.invalid')
  kitchen_user=log('kitchen-qr-v52@sample.invalid')
  cashier=log('cashier-qr-v52@sample.invalid')
  assert req('PUT',path+'/qr-settings',waiter,{'qr_mode':'pay_first'}).status_code==403
  # Earlier pay-first order remains protected despite a later mode change.
  assert req('POST',path+'/orders/'+original['order']['id']+'/kitchen',waiter,{
   'client_key':'reject-payfirst-qr-prep-v52','expected_revision':0,'stage':'preparing'
  }).status_code==409
  assert req('GET',path+'/orders/'+oid+'/print-preview?kind=receipt',kitchen_user).status_code==403
  assert ok(req('GET',path+'/orders/'+oid+'/print-preview?kind=kitchen',kitchen_user))['ticket']['paid'] is False
  assert req('POST',path+'/orders/'+oid+'/kitchen',cashier,{
   'client_key':'cashier-can-not-approve','expected_revision':0,'stage':'preparing'
  }).status_code==403
  prep={'client_key':'authorize-qr-v52-first','expected_revision':0,'stage':'preparing'}
  ok(req('POST',path+'/orders/'+oid+'/kitchen',waiter,prep))
  ok(req('POST',path+'/orders/'+oid+'/kitchen',waiter,prep))
  order=next(x for x in ok(req('GET',path+'/orders',owner))['orders'] if x['id']==oid)
  assert order['kitchen_stage']=='preparing'
  assert order['status']=='pending'
  assert order['settled_cents']==0
  assert order['service_managed']
  assert order['qr_mode']=='staff_approval'
  with server.connection() as db:
   assert db.execute('SELECT COUNT(*) FROM cash_events WHERE business_id=?',(bid,)).fetchone()[0]==0
  track=ok(guest.get('/api/public/qr-upgrade-a/track/'+oid+'?token='+new['tracking_token']))
  assert track['qr_mode']=='staff_approval'
  assert track['kitchen_stage']=='preparing'
  assert track['remaining_cents']==9500
  pending=ok(req('GET',path+'/orders/'+oid+'/print-preview?kind=receipt',cashier))['ticket']
  assert pending['paid'] is False
  assert pending['remaining_cents']==9500
  ok(req('POST',path+'/shift/open',owner,{'opening_cents':0}))
  shift=ok(req('GET',path+'/shift',owner))['shift']['id']
  payment={'client_key':'settle-qr-order-v52','expected_revision':1,'shift_id':shift,
   'tenders':[{'method':'cash','amount_cents':9500,'received_cents':10000}]}
  ok(req('POST',path+'/orders/'+oid+'/payments',cashier,payment))
  paid=ok(req('GET',path+'/orders/'+oid+'/print-preview?kind=receipt',owner))['ticket']
  assert paid['paid'] is True
  assert paid['remaining_cents']==0
  assert paid['total_cents']==9500
  assert ok(req('GET',path+'/orders',owner))['orders'][0]['status'] in ('paid','pending')
  with server.connection() as db:
   assert db.execute('SELECT SUM(amount_cents) FROM cash_events WHERE business_id=? AND kind=?',(bid,'sale')).fetchone()[0]==9500
  # No automatic kitchen start, payment, or cross-tenant data after toggling.
  assert req('GET',path+'/orders/'+oid+'/print-preview?kind=receipt',other).status_code==403
  ok(req('PUT',path+'/qr-settings',owner,{'qr_mode':'pay_first'}))
  assert ok(req('GET',path+'/orders/'+oid+'/print-preview?kind=kitchen',owner))['ticket']['total_cents']==9500
 print('OPERATIONAL_READINESS_V52_QR_PRINT_STAFF_CASH_ISOLATION_OK')
"""

def test_qr_and_print():
    with tempfile.TemporaryDirectory(prefix='kiostap-v52-') as data:
        env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1'}
        r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=130)
        assert r.returncode==0,r.stdout+'\n'+r.stderr


def test_v57_mobile_dock_is_uniform_and_hidden_by_drawer():
    """Navigation must be one equal-height row and never cover the open menu."""
    html=(ROOT/'web'/'premium_online.html').read_text(encoding='utf-8')
    js=(ROOT/'web'/'premium_online.js').read_text(encoding='utf-8')
    assert 'id="kt57-mobile-dock"' in html
    assert 'grid-template-columns:repeat(var(--kt-dock-items,5),minmax(0,1fr))' in html
    assert 'height:70px!important;min-height:70px!important;max-height:70px!important' in html
    assert '.mobile-bottom.is-drawer-open' in html and 'display:none!important' in html
    assert 'class="mobile-bottom ${state.mobile?' in js or 'class="mobile-bottom ' in js
    assert 'class="kt-dock-label"' in js
    assert "dock?.classList.toggle('is-drawer-open',state.mobile)" in js
    assert 'if(dock)dock.inert=state.mobile' in js
    assert 'aria-label="Navegación rápida"' in js
    assert '/premium_online.js?v=123-inicio&amp;live=124' in html


def test_v57_offline_recovery_actions_are_bound_before_boot():
    """Offline review cannot loop to the SW fallback; closing must never clear queue."""
    js=(ROOT/'web'/'offline.js').read_text(encoding='utf-8')
    html=(ROOT/'web'/'offline.html').read_text(encoding='utf-8')
    sw=(ROOT/'web'/'sw.js').read_text(encoding='utf-8')
    assert "function reviewOrReturn(event){" in js
    assert "event.preventDefault();" in js
    assert "if(navigator.onLine){" in js
    assert "await refreshList();" in js
    assert "function closeLocalAccess(){" in js
    assert "sessionStorage.removeItem('kt-offline-context');" in js
    assert "localStorage.removeItem('kt-offline-session');" in js
    assert "deleteDatabase" not in js
    for token in ("$('#forget')?.addEventListener('click',closeLocalAccess)",
                  "$('#return')?.addEventListener('click',reviewOrReturn)",
                  "$('#sync-shortcut')?.addEventListener('click',reviewOrReturn)"):
        assert token in js
        assert js.index(token) < js.index('async function boot()')
    assert '/offline.js?v=66' in html
    assert "kiostap-static-v066-reliable" in sw
    assert "'/sin-conexion'" in sw and "'/offline.js'" in sw


def test_v57_operator_and_offline_scripts_parse_when_node_is_available():
    import shutil
    import pytest
    executable=shutil.which('node')
    if executable is None:
        pytest.skip('Node.js not available in the Render Python image')
    for name in ('premium_online.js','offline.js','sw.js'):
        script=ROOT/'web'/name
        run=subprocess.run([executable,'--check',str(script)],
                           cwd=ROOT,capture_output=True,text=True,timeout=20)
        assert run.returncode==0,name+'\n'+run.stdout+'\n'+run.stderr


def test_v57_offline_setup_is_available_on_simple_home():
    """A customer must prepare the local cache while online; Simple cannot hide it."""
    js=(ROOT/'web'/'premium_online.js').read_text(encoding='utf-8')
    html=(ROOT/'web'/'premium_online.html').read_text(encoding='utf-8')
    sw=(ROOT/'web'/'sw.js').read_text(encoding='utf-8')
    assert "const offlineSetup=enabled&&offlineCanTakeOrders()?" in js
    assert 'offlineSetup+' in js
    assert 'data-op="offline-prepare"' in js
    assert "caches.open(OFFLINE_CACHE_V59)" in js
    assert "kiostap-static-v066-reliable" in sw
    assert 'body.kt-simple-v32 .kt57-offline-prep{' in html
    assert "${SIMPLE_MODE?'Operación':'Business Studio · Clásico'}" in js


def test_v58_insights_endpoint_and_dashboard_are_connected():
    """The upgraded owner analytics must remain visible in Simple on mobile."""
    js=(ROOT/'web'/'premium_online.js').read_text(encoding='utf-8')
    html=(ROOT/'web'/'premium_online.html').read_text(encoding='utf-8')
    import runpy
    PERIODS=runpy.run_path(str(ROOT/'finance_insights_v58.py'))['PERIODS']
    assert PERIODS==(7,30,90)
    assert "financeInsights:null" in js
    assert '/finance/insights?days=' in js
    assert "financeAdvancedDashboard()+" in js
    assert "function downloadFinanceCsv()" in js
    assert "if(op==='finance-export')" in js
    assert "function financeAdvancedDashboard()" in js
    assert "data-op=\"finance-range\"" in js
    assert 'id="kt58-analytics"' in html
    assert '/premium_online.js?v=123-inicio&amp;live=124' in html


def test_v58_end_to_end_finance_insights():
    """Run all isolated V58 finance cases in the existing Render staging build."""
    env={**os.environ,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
    env.pop('RENDER_SERVICE_ID',None)
    with tempfile.TemporaryDirectory(prefix='kiostap-v58-insights-') as data:
        env['MESA_DATA_DIR']=data
        res=subprocess.run([sys.executable,'-m','pytest','-q',
                            'tests/test_finance_insights_v58.py'],
                           cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
    assert res.returncode==0,res.stdout+'\n'+res.stderr


def test_v59_offline_preparation_requires_proven_worker_and_cached_shell():
    """A prepared flag without the current active worker is never displayed."""
    js=(ROOT/'web'/'premium_online.js').read_text(encoding='utf-8')
    html=(ROOT/'web'/'premium_online.html').read_text(encoding='utf-8')
    offline=(ROOT/'web'/'offline.js').read_text(encoding='utf-8')
    shell=(ROOT/'web'/'offline.html').read_text(encoding='utf-8')
    sw=(ROOT/'web'/'sw.js').read_text(encoding='utf-8')
    assert "async function prepareOfflineDevice()" in js
    assert "async function verifyOfflineReady()" in js
    assert "localOfflineContext()" in js
    assert "state.offlineReady=await verifyOfflineReady()" in js
    assert "const controlled=navigator.serviceWorker.controller" in js
    assert "KIOS_TAP_OFFLINE_STATUS" in js and "KIOS_TAP_OFFLINE_STATUS" in sw
    assert "new MessageChannel()" in js
    assert "const cache=await caches.open(OFFLINE_CACHE_V59)" in js
    assert "await cache.addAll(OFFLINE_ASSETS_V59" in js
    assert js.index("await cache.addAll(OFFLINE_ASSETS_V59") < js.index("localStorage.setItem('kt-offline-context-v53'")
    assert "if(id!==state.bid){try{sessionStorage.removeItem('kt-offline-context')" in js
    assert "state.offlineReady?'✓ Funciona sin internet'" in js
    assert "data-op=\"offline-open\"" in js
    assert 'data-ui-revision="68"' in html
    assert '/premium_online.js?v=123-inicio&amp;live=124' in html
    assert 'function diagnoseOffline()' in offline and "const readContext=()=>" in offline
    assert "id=\"offline-status\"" in shell and "id=\"check-status\"" in shell
    assert "fromisoformat" not in sw
    assert "self.clients.claim()" in sw
    assert "const CACHE='kiostap-static-v066-reliable'" in sw
    assert "return await cache.match('/sin-conexion')||Response.error()" in sw
    assert "if(req.method!=='GET')return;" in sw
    assert "if(url.origin!==self.location.origin)return;" in sw
    assert "if(CORE.includes(url.pathname)||OPTIONAL.includes(url.pathname))" in sw


def test_v59_local_mode_does_not_cache_private_responses_or_delete_orders():
    """Only public offline assets are cached; offline data remains in scoped IDB."""
    worker=(ROOT/'web'/'sw.js').read_text(encoding='utf-8')
    script=(ROOT/'web'/'offline.js').read_text(encoding='utf-8')
    storage=(ROOT/'web'/'offline_store_v53.js').read_text(encoding='utf-8')
    assert "if(req.method!=='GET')return" in worker
    assert "if(url.origin!==self.location.origin)return" in worker
    assert "'/api/" not in worker
    assert "'/cloud'" in worker and "'/sin-conexion'" in worker
    assert "'/premium_online.js'" not in worker
    assert "indexedDB.deleteDatabase" not in worker+script+storage
    assert "store.enqueue(ctx,revision)" in script
    assert "store.list(ctx)" in script
    assert "t.objectStore('outbox').index('scope').getAll(scope)" in storage
    assert "await registration.update()" in (ROOT/'web'/'premium_online.js').read_text(encoding='utf-8')


def test_v60_automatically_prepares_on_login_reconnect_and_business_switch():
    js=(ROOT/'web'/'premium_online.js').read_text(encoding='utf-8')
    html=(ROOT/'web'/'premium_online.html').read_text(encoding='utf-8')
    assert "function offlineCanTakeOrders(){" in js
    assert "state.role==='owner'" in js and "state.role==='waiter'" in js
    assert "state.role==='waiter'&&allowedPages().includes('orders')" in js
    assert "async function ensureOfflineAutomatically(reason='session',force=false)" in js
    assert "function scheduleOfflineAuto(reason='session')" in js
    assert "scheduleOfflineAuto('login')" in js
    assert "scheduleOfflineAuto('business-switch')" in js
    assert "scheduleOfflineAuto('reconnected')" in js
    assert "scheduleOfflineAuto('catalog-refresh')" in js
    assert "await prepareOfflineDevice()" in js
    assert "if(offlineAutoJob)return offlineAutoJob" not in js
    assert "state.offlinePreparationError=errText(e)" in js
    assert "state.offlineReady=await verifyOfflineReady().catch(()=>false)" in js
    assert "offlineAutoLastScope!==offlineScopeStamp()" in js
    assert "if(id!==state.bid){try{sessionStorage.removeItem('kt-offline-context')" in js
    assert "localStorage.setItem('kt-offline-context-v53',JSON.stringify(ctx))" in js
    assert "state.offlinePreparationError?'Copia local aún no disponible'" in js
    assert "data-op=\"offline-open\"" in js
    assert "Preparando modo sin conexión…" in js
    assert "/premium_online.js?v=123-inicio&amp;live=124" in html


def test_v60_survives_outage_without_repeating_uncertain_orders():
    js=(ROOT/'web'/'premium_online.js').read_text(encoding='utf-8')
    offline=(ROOT/'web'/'offline.js').read_text(encoding='utf-8')
    sw=(ROOT/'web'/'sw.js').read_text(encoding='utf-8')
    assert "function handoffToOfflineIfSafe(){" in js
    assert "state.pendingSubmission||" in js
    assert "if(method==='GET'&&state.offlineReady)" in js
    assert "draftSave();" in js
    assert "if(!state.draftPersisted)return false" in js
    assert "window.location.assign('/sin-conexion')" in js
    assert "offlineCanTakeOrders()?'<button" in js
    assert "if(!draft.cart.length&&!draft.pendingSubmission&&!liveCart.pendingSubmission)" in offline
    assert "await store.writeDraft(ctx,candidate,revision)" in offline
    assert "No se duplicará ni se importará automáticamente" in offline
    assert "controller.abort(),2500" in offline
    assert "const CACHE='kiostap-static-v066-reliable'" in sw
    assert "{version:66,cache:CACHE}" in sw
    assert "event.data?.version===66" in js
    assert "/offline.js?v=66" in (ROOT/'web'/'offline.html').read_text(encoding='utf-8')
