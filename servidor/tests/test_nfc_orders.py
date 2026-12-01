"""NFC gift-card setup persists before activation and is released exactly once."""
import os, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
 def req(method,path,token=None,data=None):
  return c.request(method,'/api'+path,json=data,headers={'Authorization':'Bearer '+token} if token else {})
 def ok(res,code=200):
  assert res.status_code==code,(res.status_code,res.text)
  return res.json()
 def register(name,slug,email):
  return ok(req('POST','/register',data={'business_name':name,'slug':slug,'name':'Dueño','email':email,'password':'PasswordNFCPrueba123!','template':'blank'}),201)
 owner=register('Café NFC','cafe-nfc','owner@nfc.invalid')
 admin=register('Admin NFC','admin-nfc','admin@nfc.invalid')
 with server.connection() as db:db.execute("UPDATE users SET is_platform_admin=1 WHERE email='admin@nfc.invalid'")
 bid=owner['business_id'];token=owner['token'];admin_token=admin['token']
 body={'cards':[{'title':'Mi menú','subtitle':'Consulta el menú','finish':'verde'},
                {'title':'Conócenos','subtitle':'Síguenos','finish':'prisma'}],
       'card_size':'display'}
 saved=ok(req('PUT',f'/businesses/{bid}/nfc-order',token,body))
 assert saved['order']['status']=='pending_subscription'
 assert saved['order']['card_size']=='display'
 assert saved['order']['cards'][0]['title']=='Mi menú'
 assert saved['menu_url'].endswith('/pedido/cafe-nfc')
 # New editor format: persist the Card reverse and arbitrary movable text items.
 design={'cards':[
  {'title':'Café NFC','subtitle':'Menú digital','finish':'verde','size':'standard',
   'layout':{'title':{'x':12.0,'y':25.0,'w':60.0},
             'items':[{'id':'extra-1','x':20.0,'y':65.0,'w':30.0,'text':'Bienvenidos'}]},
   'back':{'title':'Gracias','subtitle':'Vuelve pronto','finish':'verde'}},
  {'title':'Café NFC','subtitle':'Menú digital','finish':'verde','size':'display',
   'layout':{'title':{'x':12.0,'y':25.0,'w':60.0}}}
 ]}
 saved=ok(req('PUT',f'/businesses/{bid}/nfc-order',token,design))
 loaded=saved['order']
 assert loaded['cards'][0]['size']=='standard'
 assert loaded['cards'][0]['back']['title']=='Gracias'
 assert loaded['cards'][0]['layout']['items'][0]['text']=='Bienvenidos'
 assert loaded['cards'][1]['size']=='display' and 'back' not in loaded['cards'][1]
 invalid={'cards':[design['cards'][0],{**design['cards'][1],'back':{'title':'No permitido'}}]}
 assert req('PUT',f'/businesses/{bid}/nfc-order',token,invalid).status_code==422
 loaded=ok(req('GET',f'/businesses/{bid}/nfc-order',token))['order']
 assert len(loaded['cards'])==2 and loaded['card_size']=='standard'
 assert [card['size'] for card in loaded['cards']]==['standard','display']
 # FlowPass-only license must not release a KiosTap gift-card shipment.
 fp=ok(req('POST',f'/platform/businesses/{bid}/plan-codes',admin_token,
           {'plan':'flowpass_solo','days':30,'reference':'NFC-FLOWPASS-01'}),201)
 ok(req('POST',f'/businesses/{bid}/activate-plan',token,{'code':fp['code']}))
 assert ok(req('GET',f'/businesses/{bid}/nfc-order',token))['order']['status']=='pending_subscription'
 # A KiosTap-capable plan releases the saved order in the same activation transaction.
 plan=ok(req('POST',f'/platform/businesses/{bid}/plan-codes',admin_token,
             {'plan':'kiostap_esencial','days':30,'reference':'NFC-KIOSTAP-01'}),201)
 ok(req('POST',f'/businesses/{bid}/activate-plan',token,{'code':plan['code']}))
 order=ok(req('GET',f'/businesses/{bid}/nfc-order',token))['order']
 assert order['status']=='queued' and order['queued_at'] and order['card_size']=='standard'
 assert [card['size'] for card in order['cards']]==['standard','display']
 assert ok(req('GET','/platform/nfc-orders?status=queued',admin_token))['orders'][0]['id']==order['id']
 assert req('PUT',f'/platform/nfc-orders/{order["id"]}',admin_token,
            {'status':'shipped','carrier':'Paquetería','tracking_number':''}).status_code==422
 shipped=ok(req('PUT',f'/platform/nfc-orders/{order["id"]}',admin_token,
                {'status':'shipped','carrier':'Paquetería','tracking_number':'GUIA-123'}))['order']
 assert shipped['status']=='shipped' and shipped['tracking_number']=='GUIA-123'
 assert req('PUT',f'/businesses/{bid}/nfc-order',token,body).status_code==409
 print('NFC_GIFT_ORDER_OK')
'''

def test_nfc_gift_order_release():
 with tempfile.TemporaryDirectory(prefix='kios-nfc-') as data:
  env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
  result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=100)
  assert result.returncode==0,result.stdout+'\\n'+result.stderr
  assert 'NFC_GIFT_ORDER_OK' in result.stdout
