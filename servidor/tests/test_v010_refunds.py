"""Devoluciones registradas: autorización, Caja, migración y reportes."""
import os, sys, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def req(method,url,token=None,data=None):
  headers={'Authorization':'Bearer '+token} if token else {}
  return c.request(method,'/api'+url,headers=headers,json=data)
 def ok(r,code=200):
  assert r.status_code==code,(r.status_code,r.text)
  return r.json()
 first=ok(req('POST','/register',data={'business_name':'Prueba Caja','slug':'prueba-caja','name':'Dueño Uno','email':'uno@test.invalid','password':'PassDePruebaOperativa123!','template':'cafe'}),201)
 bid=first['business_id'];owner=first['token']
 product=ok(req('GET',f'/businesses/{bid}/products',owner))['products'][0]
 staff=ok(req('POST',f'/businesses/{bid}/staff',owner,{'name':'Empleado caja','email':'caja@test.invalid','password':'PassDePruebaCaja123!','role':'cashier'}))
 cashier=ok(req('POST','/login',data={'email':'caja@test.invalid','password':'PassDePruebaCaja123!'}))['token']
 kitchen=ok(req('POST',f'/businesses/{bid}/staff',owner,{'name':'Empleado cocina','email':'cocina@test.invalid','password':'PassDePruebaCocina123!','role':'kitchen'}))
 cook=ok(req('POST','/login',data={'email':'cocina@test.invalid','password':'PassDePruebaCocina123!'}))['token']
 other=ok(req('POST','/register',data={'business_name':'Otra tienda','slug':'otra-tienda','name':'Dueño Dos','email':'dos@test.invalid','password':'PassDePruebaOperativa456!','template':'cafe'}),201)
 otherowner=other['token'];otherbid=other['business_id']
 ok(req('POST',f'/businesses/{bid}/shift/open',cashier,{'opening_cents':30000}))
 created=ok(req('POST',f'/businesses/{bid}/orders',owner,{'client_key':'refund-check-v0102-10001','lines':[{'product_id':product['id'],'quantity':2}]}))['order']
 oid=created['id'];total=created['total_cents'];path=f'/businesses/{bid}/orders/{oid}'
 assert req('POST',path+'/refund',owner,{'reason':'El cliente lo devolvió'}).status_code==409
 ok(req('POST',path+'/status',cashier,{'status':'paid','received_cents':total+100}))
 assert req('POST',path+'/refund',cashier,{'reason':'Cliente no lo quiso'}).status_code==403
 assert req('POST',path+'/refund',cook,{'reason':'Cliente no lo quiso'}).status_code==403
 assert req('POST',path+'/refund',otherowner,{'reason':'Cliente no lo quiso'}).status_code==403
 assert req('POST',path+'/refund',owner,{'reason':'x'}).status_code==422
 assert req('POST',path+'/refund',owner,{'reason':'          '}).status_code==400
 returned=ok(req('POST',path+'/refund',owner,{'reason':'Producto equivocado'}))
 assert returned['status']=='refunded' and returned['refund_cents']==total
 assert req('POST',path+'/refund',owner,{'reason':'Producto equivocado'}).status_code==409
 assert req('POST',path+'/status',cook,{'status':'ready'}).status_code==409
 orders=ok(req('GET',f'/businesses/{bid}/orders',owner))['orders']
 row=next(x for x in orders if x['id']==oid)
 assert row['status']=='refunded' and row['refund_reason']=='Producto equivocado'
 shift=ok(req('GET',f'/businesses/{bid}/shift',cashier))['shift']
 assert shift['expected_cents']==30000
 assert [x['kind'] for x in shift['events']].count('sale')==1
 assert [x['kind'] for x in shift['events']].count('refund')==1
 report=ok(req('GET',f'/businesses/{bid}/reports',owner))
 assert report['gross_cents']==total and report['refunded_cents']==total and report['net_cents']==0,report
 assert report['gross_count']==1 and report['refunded_count']==1 and report['count']==0
 assert sum(report['by_day'].values())==0
 audits=ok(req('GET',f'/businesses/{bid}/audit',owner))['events']
 assert any(x['action']=='cash_refund' for x in audits)
 # Segundo pedido, devolución con un turno distinto del que recibió la venta.
 p2=ok(req('POST',f'/businesses/{bid}/orders',owner,{'client_key':'refund-check-v0102-10002','lines':[{'product_id':product['id'],'quantity':1}]}))['order']
 ok(req('POST',f'/businesses/{bid}/orders/{p2["id"]}/status',cashier,{'status':'paid','received_cents':p2['total_cents']}))
 report=ok(req('GET',f'/businesses/{bid}/reports',owner))
 assert report['net_cents']==p2['total_cents'] and report['refunded_cents']==total
 ok(req('POST',f'/businesses/{bid}/shift/close',owner,{'counted_cents':30000+p2['total_cents']}))
 assert req('POST',f'/businesses/{bid}/orders/{p2["id"]}/refund',owner,{'reason':'Venta de ayer'}).status_code==409
 ok(req('POST',f'/businesses/{bid}/shift/open',owner,{'opening_cents':20000}))
 ok(req('POST',f'/businesses/{bid}/orders/{p2["id"]}/refund',owner,{'reason':'Venta de ayer'}))
 shift=ok(req('GET',f'/businesses/{bid}/shift',owner))['shift']
 assert shift['expected_cents']==20000-p2['total_cents']
 assert ok(req('GET',f'/businesses/{bid}/reports',owner))['net_cents']==0
 print('REFUNDS_OK')
'''
def test_refunds_end_to_end():
 with tempfile.TemporaryDirectory(prefix='mesa-refunds-') as d:
  env={**os.environ,'MESA_DATA_DIR':d,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
  r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=60)
  assert r.returncode==0,r.stdout+'\n'+r.stderr
  assert 'REFUNDS_OK' in r.stdout

def test_existing_db_migrates_without_losing_orders():
    """Abrir una base de v0.10.1 debe conservar sus órdenes y agregar columnas."""
    script=r'''
import sqlite3, pathlib, os
root=pathlib.Path(os.environ['MESA_DATA_DIR']);root.mkdir(parents=True,exist_ok=True)
db=root/'mesa_lista.sqlite3'
with sqlite3.connect(db) as con:
    con.execute("""CREATE TABLE orders(id TEXT PRIMARY KEY,business_id TEXT,folio INTEGER,business_day TEXT,
        status TEXT CHECK(status IN ('pending','paid','ready','delivered','cancelled')),
        items TEXT,total_cents INTEGER,mode TEXT,customer TEXT,public_order INTEGER,device_hash TEXT,
        ip_hash TEXT,tracking_hash TEXT,client_key TEXT,created_at TEXT,updated_at TEXT,
        paid_at TEXT,ready_at TEXT,delivered_at TEXT)""")
    con.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(
        'pedido-historico','business-old',42,'2026-10-22','delivered','[]',4500,'here','',0,
        None,None,None,'historic-key','2026-10-22T12:00:00Z','2026-10-22T12:00:00Z',
        '2026-10-22T12:00:00Z',None,None))
import server
with server.connection() as con:
    cols={x['name'] for x in con.execute('PRAGMA table_info(orders)')}
    assert 'refunded_at' in cols and 'refund_reason' in cols
    row=con.execute('SELECT id,total_cents,refunded_at FROM orders WHERE id=?',('pedido-historico',)).fetchone()
    assert row['total_cents']==4500 and row['refunded_at'] is None
print('MIGRATED_OK')
'''
    with tempfile.TemporaryDirectory(prefix='mesa-migrate-') as d:
        env={**os.environ,'MESA_DATA_DIR':d,'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_PRODUCTION':'0'}
        r=subprocess.run([sys.executable,'-c',script],cwd=str(ROOT),env=env,capture_output=True,text=True,timeout=15)
        assert r.returncode==0,r.stdout+'\n'+r.stderr
        assert 'MIGRATED_OK' in r.stdout
