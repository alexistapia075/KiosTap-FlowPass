"""Se ejecuta en proceso limpio: Caja, reportes locales y pedido QR reintentable."""
import os, sys, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
from datetime import datetime, timezone
with TestClient(server.app) as c:
 def api(url,verb='GET',data=None,auth=None):
  return c.request(verb, '/api'+url, json=data, headers={'Authorization':'Bearer '+auth} if auth else {})
 owner=api('/register','POST',{'business_name':'Café Caja','slug':'cafe-caja','name':'Dueño de pruebas','email':'dueno@ejemplo.invalid','password':'PasswordDePrueba2026!','template':'cafe'})
 assert owner.status_code==201,owner.text
 bid=owner.json()['business_id'];owner_token=owner.json()['token']
 p=api('/businesses/'+bid+'/products',auth=owner_token).json()['products'][0]
 cash=api('/businesses/'+bid+'/staff','POST',{'name':'Cajera','email':'caja@ejemplo.invalid','password':'ClaveCajaDePrueba2026!','role':'cashier'},owner_token)
 assert cash.status_code==200,cash.text
 cashier=api('/login','POST',{'email':'caja@ejemplo.invalid','password':'ClaveCajaDePrueba2026!'}).json()['token']
 assert api('/businesses/'+bid+'/shift/open','POST',{'opening_cents':5000},cashier).status_code==200
 url='/businesses/'+bid+'/orders'
 created=api(url,'POST',{'client_key':'cash-test-unique-2026-abc','lines':[{'product_id':p['id'],'quantity':2}]},owner_token)
 assert created.status_code==200,created.text
 o=created.json()['order'];id=o['id'];total=o['total_cents'];statusurl=url+'/'+id+'/status'
 assert api(statusurl,'POST',{'status':'paid'},cashier).status_code==400, 'No cobrar sin monto recibido'
 assert api(statusurl,'POST',{'status':'paid','received_cents':total-1},cashier).status_code==400
 assert api(statusurl,'POST',{'status':'paid','received_cents':total+500},cashier).status_code==200
 assert api(statusurl,'POST',{'status':'paid','received_cents':total+500},cashier).status_code==409,'No duplicar cobros'
 assert api(statusurl,'POST',{'status':'cancelled'},owner_token).status_code==409,'No borrar ventas ya cobradas'
 shift=api('/businesses/'+bid+'/shift',auth=cashier).json()['shift']
 sales=[e for e in shift['events'] if e['kind']=='sale']
 assert len(sales)==1 and sales[0]['amount_cents']==total,shift
 assert shift['expected_cents']==5000+total,shift
 assert api(statusurl,'POST',{'status':'ready'},cashier).status_code==403,'Solo cocina o dueño preparan'
 kitchen=api('/businesses/'+bid+'/staff','POST',{'name':'Cocinero','email':'cocina@ejemplo.invalid','password':'ClaveCocinaPrueba2026!','role':'kitchen'},owner_token)
 assert kitchen.status_code==200
 kitchen_token=api('/login','POST',{'email':'cocina@ejemplo.invalid','password':'ClaveCocinaPrueba2026!'}).json()['token']
 assert api(statusurl,'POST',{'status':'ready'},kitchen_token).status_code==200
 assert api(statusurl,'POST',{'status':'delivered'},kitchen_token).status_code==200
 # 03:30 UTC equivale a 21:30 del día anterior en México en octubre.
 with server.connection() as db:
  db.execute('UPDATE orders SET paid_at=? WHERE id=?',('2026-10-23T03:30:00+00:00',id))
 reports=api('/businesses/'+bid+'/reports',auth=owner_token).json()
 assert reports['by_day'].get('2026-10-22')==total,reports
 assert reports['count']==1
 # GET del menú precarga la cookie ANTES del primer pedido; la misma clave se reintenta sin duplicar.
 cookie_get=api('/public/cafe-caja')
 assert cookie_get.status_code==200 and 'ml_device' in c.cookies
 clientkey='customer-qr-safe-20261023-unique'
 guest=api('/public/cafe-caja/orders','POST',{'client_key':clientkey,'lines':[{'product_id':p['id'],'quantity':1}]})
 assert guest.status_code==201,guest.text
 repeated=api('/public/cafe-caja/orders','POST',{'client_key':clientkey,'lines':[{'product_id':p['id'],'quantity':1}]})
 assert repeated.status_code==201,repeated.text
 assert guest.json()['order']['id']==repeated.json()['order']['id']
 assert api('/public/cafe-caja/track/'+guest.json()['order']['id']+'?token='+guest.json()['tracking_token']).status_code==200
 print('OK: Caja íntegra, permisos, MX, QR único y seguimiento')
'''
def test_cash_integrity_and_qr():
 with tempfile.TemporaryDirectory(prefix='mesa-integridad-') as d:
  env={**os.environ,'MESA_DATA_DIR':d,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  res=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=60)
  assert res.returncode==0,res.stdout+'\n'+res.stderr
  assert 'OK: Caja íntegra' in res.stdout

