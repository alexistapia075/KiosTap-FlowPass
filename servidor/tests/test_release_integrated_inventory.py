"""Commercial integrated release: real server cookie/session/CSRF, tenant, cash and inventory.
Each subprocess imports server with its OWN temp storage, never an existing pilot DB.
"""
import os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
from concurrent.futures import ThreadPoolExecutor
import server,sqlite3

def api(c,method,path,data=None):
  return c.request(method,'/api'+path,json=data,headers={'X-CSRF-Token':c.cookies.get('kt_csrf','')})
def good(r,expected=200):
  assert r.status_code==expected,(r.status_code,r.text)
  return r.json()
def register(c,slug):
  return good(api(c,'POST','/register',{'business_name':slug,'slug':slug,'name':'Owner',
    'email':slug+'@example.invalid','password':'GoodLongPass1234$$','template':'cafe',
    'accept_terms':True,'acknowledge_privacy':True}),201)['business_id']
with TestClient(server.app) as a,TestClient(server.app) as b:
  bid=register(a,'inventario-alfa')
  other=register(b,'inventario-beta')
  assert a.cookies.get('kt_session') and a.cookies.get('kt_csrf')
  assert good(api(a,'GET',f'/businesses/{bid}/inventory'))['ingredients']==[]
  assert api(a,'GET',f'/businesses/{other}/inventory').status_code==403
  assert api(b,'GET',f'/businesses/{bid}/profitability').status_code==403
  product=good(api(a,'GET',f'/businesses/{bid}/products'))['products'][0]
  another=good(api(b,'GET',f'/businesses/{other}/products'))['products'][0]
  add=good(api(a,'POST',f'/businesses/{bid}/inventory/ingredients',{
     'name':'Frijol','unit':'pieza','stock_milli':3000,'alert_milli':1000,'cost_per_unit_cents':300}),201)['id']
  # same ingredient identifier from another shop never accepted
  assert api(b,'PUT',f'/businesses/{other}/inventory/products/{another["id"]}/recipe',
      {'ingredients':[{'ingredient_id':add,'quantity_milli':1000}]}).status_code==400
  assert api(a,'PUT',f'/businesses/{bid}/inventory/products/{another["id"]}/recipe',
      {'ingredients':[{'ingredient_id':add,'quantity_milli':1000}]}).status_code==404
  good(api(a,'PUT',f'/businesses/{bid}/inventory/products/{product["id"]}/recipe',
      {'ingredients':[{'ingredient_id':add,'quantity_milli':1000}]}))
  good(api(a,'POST',f'/businesses/{bid}/shift/open',{'opening_cents':0}))
  data={'lines':[{'product_id':product['id'],'quantity':2}], 'client_key':'unique-inventory-order-0001'}
  oid=good(api(a,'POST',f'/businesses/{bid}/orders',data))['order']['id']
  payment={'status':'paid','received_cents':product['price_cents']*2}
  good(api(a,'POST',f'/businesses/{bid}/orders/{oid}/status',payment))
  assert api(a,'POST',f'/businesses/{bid}/orders/{oid}/status',payment).status_code==409
  inv=good(api(a,'GET',f'/businesses/{bid}/inventory'))
  assert inv['ingredients'][0]['stock_milli']==1000, inv
  assert len([m for m in inv['movements'] if m['order_id']==oid])==1
  report=good(api(a,'GET',f'/businesses/{bid}/profitability'))
  assert report['orders_with_complete_cost']==1 and report['known_ingredient_cost_cents']==600,report
  # A later cost update must NOT rewrite an already paid order snapshot
  good(api(a,'PUT',f'/businesses/{bid}/inventory/ingredients/{add}',{
    'name':'Frijol','unit':'pieza','alert_milli':1000,'cost_per_unit_cents':900}))
  report=good(api(a,'GET',f'/businesses/{bid}/profitability'))
  assert report['known_ingredient_cost_cents']==600,report
  # Insufficient stock must undo the status transition, cash event and any stock deduction
  second=good(api(a,'POST',f'/businesses/{bid}/orders',{
      'lines':[{'product_id':product['id'],'quantity':2}], 'client_key':'unique-inventory-order-0002'}))['order']['id']
  assert api(a,'POST',f'/businesses/{bid}/orders/{second}/status',payment).status_code==409
  with server.connection() as db:
      assert db.execute('SELECT status FROM orders WHERE id=?',(second,)).fetchone()[0]=='pending'
      assert db.execute('SELECT COUNT(*) FROM cash_events WHERE order_id=?',(second,)).fetchone()[0]==0
      assert db.execute('SELECT COUNT(*) FROM inventory_order_costs WHERE order_id=?',(second,)).fetchone()[0]==0
  assert good(api(a,'GET',f'/businesses/{bid}/inventory'))['ingredients'][0]['stock_milli']==1000
  assert api(b,'POST',f'/businesses/{bid}/inventory/ingredients/{add}/adjust',{'delta_milli':1000,'reason':'cross shop'}).status_code==403
  good(api(a,'POST',f'/businesses/{bid}/inventory/ingredients/{add}/adjust',{'delta_milli':2000,'reason':'Compra verificada'}))
  assert api(a,'POST',f'/businesses/{bid}/inventory/ingredients/{add}/adjust',{'delta_milli':-999999,'reason':'Merma'}).status_code==409
  good(api(a,'POST',f'/businesses/{bid}/orders/{second}/status',payment))
  report=good(api(a,'GET',f'/businesses/{bid}/profitability'))
  assert report['orders_with_complete_cost']==2 and report['known_ingredient_cost_cents']==2400, report
  assert good(api(b,'GET',f'/businesses/{other}/inventory'))['ingredients']==[]
  # cash refund must remain exactly once and inventory NOT magically restocked
  good(api(a,'POST',f'/businesses/{bid}/orders/{oid}/refund',{'reason':'Reembolso por producto dañado'}))
  assert api(a,'POST',f'/businesses/{bid}/orders/{oid}/refund',{'reason':'Reembolso repetido'}).status_code==409
  report=good(api(a,'GET',f'/businesses/{bid}/profitability'))
  assert report['orders_not_refunded']==1, report
  with server.connection() as db:
      assert db.execute('SELECT COUNT(*) FROM cash_events WHERE order_id=? AND kind="refund"',(oid,)).fetchone()[0]==1
  assert good(api(a,'GET',f'/businesses/{bid}/inventory'))['ingredients'][0]['stock_milli']==1000
  assert a.get('/inventario').status_code==200
  assert a.get('/').status_code==200
  # Platform console now accepts the production-style cookie (no Bearer header).
  assert api(a,'GET','/platform/businesses').status_code==403
  with server.connection() as db:
      db.execute('INSERT INTO users(id,email,display_name,password_hash,active,is_platform_admin) VALUES (?,?,?,?,1,1)',
                 ('admin-releasetest','adminrelease@example.invalid','Admin',server.new_hash('AdminPass1234$$')))
  with TestClient(server.app) as admin:
      good(api(admin,'POST','/login',{'email':'adminrelease@example.invalid','password':'AdminPass1234$$'}))
      assert good(api(admin,'GET','/platform/businesses'))['businesses']
      # Missing CSRF on unsafe private endpoint must be rejected.
      assert admin.post('/api/platform/backups/run').status_code==403
  print('INTEGRATION_E2E_OK')
'''

def test_commerce_inventory_e2e():
    with tempfile.TemporaryDirectory(prefix='kiostap-rc-') as root:
        env={**os.environ,'MESA_DATA_DIR':root,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'0'}
        result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                              text=True,capture_output=True,timeout=130)
        assert result.returncode==0,result.stdout+'\n'+result.stderr
        assert 'INTEGRATION_E2E_OK' in result.stdout
