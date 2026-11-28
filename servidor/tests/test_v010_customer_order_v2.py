"""Isolated backend integration: public menu photos, per-line notes and tracking."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
import io,uuid
from PIL import Image
from fastapi.testclient import TestClient
from server import app
client=TestClient(app)
r=client.post('/api/register',headers={'X-KiosTap-Cookie-Auth':'1'},json={
 'business_name':'Customer V2 Test','slug':'customer-v2-test','name':'Owner',
 'email':'customer-v2@sample.invalid','password':'SafePassword!2026',
 'template':'blank','accept_terms':True,'acknowledge_privacy':True})
assert r.status_code==201,r.text
bid=r.json()['business_id']
csrf={'X-CSRF-Token':client.cookies['kt_csrf']}
p=client.post('/api/businesses/'+bid+'/products',headers=csrf,json={
 'name':'Taco test','category':'Comida','description':'Prueba de foto y nota',
 'price_cents':7500,'available':True,'extras':[{'name':'Extra salsa','price_cents':1500}]})
assert p.status_code==201,p.text
pid=p.json()['id']
img=io.BytesIO();Image.new('RGB',(320,240),'#6fc49d').save(img,'PNG')
upload=client.post('/api/businesses/'+bid+'/products/'+pid+'/photo',headers=csrf,files={'file':('dish.png',img.getvalue(),'image/png')})
assert upload.status_code==200,upload.text
photo=upload.json()['url'];assert photo.endswith('.webp') and photo.startswith('/uploads/'+bid+'/')
public=TestClient(app)
menu=public.get('/api/public/customer-v2-test')
assert menu.status_code==200,menu.text
product=next(x for x in menu.json()['products'] if x['id']==pid)
assert product['photo']==photo
extra_id=product['extras'][0]['id']
payload={'lines':[{'product_id':pid,'quantity':1,'extra_ids':[extra_id],'note':'Sin cilantro; salsa aparte'}],
 'customer':'Cliente de prueba','mode':'takeout','table_id':None,'payment_timing':'before',
 'expected_total_cents':9000,'client_key':uuid.uuid4().hex}
order=public.post('/api/public/customer-v2-test/orders',json=payload)
assert order.status_code==201,order.text
j=order.json();assert j['order']['total_cents']==9000
assert j['order']['items'][0]['note']=='Sin cilantro; salsa aparte'
assert j['order']['items'][0]['extras'][0]['id']==extra_id
track=public.get('/api/public/customer-v2-test/track/'+j['order']['id']+'?token='+j['tracking_token'])
assert track.status_code==200,track.text
assert track.json()['status']=='pending' and track.json()['total_cents']==9000
orders=client.get('/api/businesses/'+bid+'/orders')
assert orders.status_code==200,orders.text
saved=next(x for x in orders.json()['orders'] if x['id']==j['order']['id'])
assert saved['items'][0]['note']=='Sin cilantro; salsa aparte'
print('CUSTOMER_V2_PUBLIC_ORDER_PHOTO_NOTE_TRACKING_OK')
"""
def test_public_customer_order_photo_note_tracking():
    with tempfile.TemporaryDirectory(prefix='kiostap-customer-v2-') as data:
        env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
        result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
        assert result.returncode==0,result.stdout+'\n'+result.stderr
