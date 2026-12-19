"""v0.45: retry-safe orders, serialised cash/booking changes, isolated restoration."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

SCENARIO=r'''
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
import sqlite3
import server
from pathlib import Path
from backup_manager import create_backup
from scripts.verify_restore_drill_v045 import verify_restoration

with TestClient(server.app) as c:
    def request(method,path,token=None,body=None):
        headers={'Authorization':'Bearer '+token} if token else {}
        return c.request(method,'/api'+path,headers=headers,json=body)
    def good(response, status=200):
        assert response.status_code==status,(response.status_code,response.text)
        return response.json()
    def register(slug):
        return good(request('POST','/register',body={'business_name':slug,'slug':slug,
                'name':'Dueño','email':slug+'@example.invalid',
                'password':'StrongPassword12345!!','template':'cafe'}),201)
    shop=register('reliability-one');other=register('reliability-two')
    bid=shop['business_id'];owner=shop['token']
    product=good(request('GET',f'/businesses/{bid}/products',owner))['products'][0]
    data={'client_key':'retry-idempotence-2026-00001','lines':[{'product_id':product['id'],'quantity':1}],'kitchen_note':'Sin cebolla, salsa aparte'}
    # Todos los reintentos paralelos con la misma clave obtienen el mismo pedido.
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses=list(pool.map(lambda _:request('POST',f'/businesses/{bid}/orders',owner,data),range(4)))
    orders=[good(r)['order'] for r in responses]
    assert len({o['id'] for o in orders})==1,orders
    assert orders[0]['kitchen_note']=='Sin cebolla, salsa aparte',orders[0]
    oid=orders[0]['id']
    assert request('POST',f'/businesses/{bid}/orders',owner,{**data,'lines':[{'product_id':product['id'],'quantity':2}]}).status_code==409
    assert request('POST',f'/businesses/{bid}/orders',owner,{**data,'customer':'Otro cliente'}).status_code==409
    assert request('POST',f'/businesses/{bid}/orders',owner,{**data,'kitchen_note':'Con cebolla'}).status_code==409
    assert request('GET',f'/businesses/{bid}/orders/by-client-key/{data["client_key"]}',other['token']).status_code==403
    assert len(good(request('GET',f'/businesses/{bid}/orders',owner))['orders'])==1
    # Cambios simultáneos a cobrado: exactamente un asiento de caja.
    good(request('POST',f'/businesses/{bid}/shift/open',owner,{'opening_cents':20000}))
    payment={'status':'paid','received_cents':orders[0]['total_cents']}
    with ThreadPoolExecutor(max_workers=2) as pool:
        payments=list(pool.map(lambda _:request('POST',f'/businesses/{bid}/orders/{oid}/status',owner,payment),range(2)))
    assert sorted(r.status_code for r in payments)==[200,409],[r.text for r in payments]
    with server.connection() as db:
        assert db.execute("SELECT COUNT(*) FROM cash_events WHERE business_id=? AND order_id=? AND kind='sale'",(bid,oid)).fetchone()[0]==1
        assert db.execute("SELECT COUNT(*) FROM orders WHERE business_id=? AND client_key=?",(bid,data['client_key'])).fetchone()[0]==1
    # Retry del cliente público con misma cookie, misma clave: igual ID; contenido distinto: 409.
    good(request('GET','/public/reliability-one'))
    public={'client_key':'public-retry-key-2026-00001','lines':[{'product_id':product['id'],'quantity':1}],'kitchen_note':'Alergia a cacahuate'}
    first=good(request('POST','/public/reliability-one/orders',body=public),201)
    again=good(request('POST','/public/reliability-one/orders',body=public),201)
    assert first['order']['id']==again['order']['id']
    assert first['order']['kitchen_note']=='Alergia a cacahuate'
    assert request('POST','/public/reliability-one/orders',body={**public,'lines':[{'product_id':product['id'],'quantity':3}]}).status_code==409
    assert request('POST','/public/reliability-one/orders',body={**public,'kitchen_note':'Sin gluten'}).status_code==409
    # El respaldo se restaura SOLO en temporal; validar archivos y conteos sin tocar el piloto.
    result=create_backup(server.DB,server.TRACK_KEY_FILE,server.MEDIA,server.BACKUPS)
    before=server.DB.read_bytes()
    recovery=verify_restoration(server.BACKUPS/result['file'])
    assert recovery['ok'] and recovery['table_counts']['orders']==2,recovery
    assert recovery['active_data_modified'] is False and server.DB.read_bytes()==before
    print('RELIABILITY_CORE_V045_OK')
'''

def test_reliability_core_e2e():
    with tempfile.TemporaryDirectory(prefix='kios-reliability-') as directory:
        env={**os.environ,'MESA_DATA_DIR':directory,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1'}
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
        assert 'RELIABILITY_CORE_V045_OK' in p.stdout

BOOKING_SCENARIO=r'''
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient
import server

with TestClient(server.app) as c:
    def req(method,path,token=None,body=None):
        h={'Authorization':'Bearer '+token} if token else {}
        return c.request(method,'/api'+path,headers=h,json=body)
    def ok(r,code=200):
        assert r.status_code==code,(r.status_code,r.text)
        return r.json()
    def register(slug):
        return ok(req('POST','/register',body={'business_name':slug,'slug':slug,
                'name':'Dueño','email':slug+'@test.invalid','password':'StrongPassword789!@#',
                'template':'blank'}),201)
    shop=register('booking-stress');admin=register('booking-stress-admin')
    with server.connection() as db:
        db.execute('UPDATE users SET is_platform_admin=1 WHERE email=?',('booking-stress-admin@test.invalid',))
    until=(datetime.now(timezone.utc)+timedelta(days=30)).isoformat()
    bid=shop['business_id'];token=shop['token']
    ok(req('PUT',f'/platform/businesses/{bid}/flowpass-license',admin['token'],{
        'active':True,'paid_until':until,'payment_reference':'V045-TEST'}))
    ok(req('PUT',f'/platform/businesses/{bid}',admin['token'],{'active':True,'subscription':'flowpass_only'}))
    base=f'/flowpass/businesses/{bid}'
    ok(req('PUT',base+'/settings',token,{'enabled':True,'business_type':'barbershop','service_minutes':30,'stations':1,'services':['Corte']}))
    ok(req('POST',base+'/finance/services',token,{'name':'Corte','minutes':30,'price_cents':30000}),201)
    service=ok(req('GET',base+'/finance',token))['services'][0]
    ok(req('PUT',base+'/finance/services/'+service['id'],token,{'name':'Corte','minutes':30,'price_cents':30000}))
    pro=ok(req('POST',base+'/appointments/professionals',token,{
        'name':'Profesional Uno','days':[0,1,2,3,4,5,6],'opens':'09:00','closes':'19:00','active':True}),201)
    day=(datetime.now(ZoneInfo('America/Mexico_City'))+timedelta(days=3)).date().isoformat()
    path='/flowpass/public/booking-stress/booking/reservations'
    base_payload={'service_id':service['id'],'professional_id':pro['id'],
        'day':day,'start_time':'10:00'}
    payloads=[{**base_payload,'customer':f'Cliente {i}','client_key':f'stress-booking-2026-{i:05d}'} for i in range(8)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses=list(pool.map(lambda p:req('POST',path,body=p),payloads))
    codes=[r.status_code for r in responses]
    assert codes.count(201)==1,codes
    assert codes.count(409)==7,[(r.status_code,r.text) for r in responses]
    with server.connection() as db:
        rows=db.execute("SELECT id FROM fp_appointments WHERE business_id=? AND professional_id=? AND local_day=? AND local_time='10:00' AND status='booked'",(bid,pro['id'],day)).fetchall()
        assert len(rows)==1,rows
    print('RELIABILITY_BOOKING_V045_OK')
'''

def test_simultaneous_public_booking_one_winner():
    with tempfile.TemporaryDirectory(prefix='flow-booking-stress-') as directory:
        env={**os.environ,'MESA_DATA_DIR':directory,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_LEGACY_BEARER_AUTH':'1'}
        p=subprocess.run([sys.executable,'-c',BOOKING_SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=120)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
        assert 'RELIABILITY_BOOKING_V045_OK' in p.stdout
