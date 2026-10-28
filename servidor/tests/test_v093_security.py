"""Pruebas críticas del piloto conectado de Mesa Lista v0.9.3."""
import os, sys, tempfile
from pathlib import Path
from fastapi.testclient import TestClient

with tempfile.TemporaryDirectory(prefix='mesa-v093-') as tmp:
    os.environ['MESA_DATA_DIR']=tmp
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import server
    with TestClient(server.app) as c:
        def send(path, method='GET', body=None, token=None):
            headers={'Authorization':f'Bearer {token}'} if token else {}
            return c.request(method,'/api'+path,headers=headers,json=body)
        def created_business(slug, owner):
            r=send('/register','POST',{'business_name':slug,'slug':slug,'name':owner,'email':owner+'@demo.test','password':'ClaveSeguraParaPrueba2026!','template':'cafe'})
            assert r.status_code==201, r.text
            return r.json()
        first=created_business('cafeteria-v093','dueñoa')
        second=created_business('taqueria-v093','dueñob')
        a,b=first['business_id'],second['business_id']
        owner=first['token']
        cashier_req=send(f'/businesses/{a}/staff','POST',{'name':'Caja López','email':'caja-v093@example.test','password':'ClaveInicialDeCaja2026!','role':'cashier'},owner)
        assert cashier_req.status_code==200,cashier_req.text
        cashier_id=cashier_req.json()['id']
        cashier_login=send('/login','POST',{'email':'caja-v093@example.test','password':'ClaveInicialDeCaja2026!'})
        assert cashier_login.status_code==200
        cashier=cashier_login.json()['token']
        assert send(f'/businesses/{a}/products',token=cashier).status_code==200
        assert send(f'/businesses/{b}/products',token=cashier).status_code==403
        pid=send(f'/businesses/{a}/products',token=owner).json()['products'][0]['id']
        data={'lines':[{'product_id':pid,'quantity':1}], 'client_key':'not-duplicate-key-934','mode':'here'}
        assert send(f'/businesses/{a}/orders','POST',data,cashier).status_code==403
        assert send(f'/businesses/{a}/products','POST',{'name':'Hack','category':'X','price_cents':50},cashier).status_code==403
        assert send(f'/businesses/{a}/staff','POST',{'name':'Hack','email':'hack@demo.test','password':'ClaveSegura1234567!','role':'cashier'},cashier).status_code==403
        assert send('/platform/businesses',token=cashier).status_code==403
        order=send(f'/businesses/{a}/orders','POST',data,owner)
        assert order.status_code==200,order.text
        oid=order.json()['order']['id']
        assert send(f'/businesses/{a}/orders/{oid}/status','POST',{'status':'ready'},cashier).status_code==409
        assert send(f'/businesses/{a}/shift/open','POST',{'opening_cents':10000},cashier).status_code==200
        assert send(f'/businesses/{a}/orders/{oid}/status','POST',{'status':'paid','received_cents':10000},cashier).status_code==200
        before=send('/me',token=cashier);assert before.status_code==200
        newpass='UnaClaveNuevaParaCaja2026!'
        assert send(f'/businesses/{a}/staff/{cashier_id}/reset-password','POST',{'new_password':newpass},cashier).status_code==403
        assert send(f'/businesses/{a}/staff/{cashier_id}/reset-password','POST',{'new_password':newpass},owner).status_code==200
        assert send('/me',token=cashier).status_code==401, 'Restablecer clave debe invalidar sesiones anteriores'
        assert send('/login','POST',{'email':'caja-v093@example.test','password':'ClaveInicialDeCaja2026!'}).status_code==401
        cashier=send('/login','POST',{'email':'caja-v093@example.test','password':newpass}).json()['token']
        assert send('/logout','POST',token=cashier).status_code==200
        assert send('/me',token=cashier).status_code==401, 'Salir debe invalidar la sesión en servidor'
        assert send(f'/businesses/{a}/staff/{cashier_id}/deactivate','POST',{},owner).status_code==200
        cashier=send('/login','POST',{'email':'caja-v093@example.test','password':newpass}).json()['token']
        assert send(f'/businesses/{a}/orders',token=cashier).status_code==403
        assert send(f'/businesses/{a}/staff/{cashier_id}/reactivate','POST',{},owner).status_code==200
        assert send(f'/businesses/{a}/orders',token=cashier).status_code==200
        ownchange=send('/account/change-password','POST',{'current_password':'ClaveSeguraParaPrueba2026!','new_password':'NuevoDueñoSeguro2026!'},owner)
        assert ownchange.status_code==200,ownchange.text
        assert send('/login','POST',{'email':'dueñoa@demo.test','password':'ClaveSeguraParaPrueba2026!'}).status_code==401
        assert send('/login','POST',{'email':'dueñoa@demo.test','password':'NuevoDueñoSeguro2026!'}).status_code==200
        assert send('/me',token=owner).status_code==200
        with server.connection() as con:
            admin_id=server.tid()
            con.execute('INSERT INTO users(id,email,display_name,password_hash,is_platform_admin) VALUES(?,?,?,?,1)',(admin_id,'platform@example.test','Administrador',server.new_hash('ClaveUnicaAdministracion2026!')))
        admin=send('/login','POST',{'email':'platform@example.test','password':'ClaveUnicaAdministracion2026!'}).json()['token']
        assert send('/platform/businesses',token=admin).status_code==200
        with TestClient(server.app) as anon:
            assert anon.get('/api/platform/businesses').status_code in (401,403)
        assert c.get('/cloud').status_code==200
        assert c.get('/premium.css').status_code==200
        assert c.get('/premium_online.js').status_code==200
        assert 'auth-promo' in c.get('/cloud').text or 'premium_online.js' in c.get('/cloud').text
        # WebSocket: solo usuarios autorizados, separados por negocio.
        with c.websocket_connect('/api/live/'+a) as ws:
            ws.send_json({'token':admin})
            assert ws.receive_json()['type']=='connected'
        # Una cookie de administrador NO debe contaminar la prueba del cajero.
        # v0.44 prefiere la cookie del navegador sobre el token legado de prueba.
        with TestClient(server.app).websocket_connect('/api/live/'+a) as ws:
            ws.send_json({'token':cashier})
            assert ws.receive_json()['type']=='connected'
        try:
            with TestClient(server.app).websocket_connect('/api/live/'+b) as ws:
                ws.send_json({'token':cashier})
                ws.receive_json()
            raise AssertionError('Cajero recibió eventos ajenos al negocio')
        except Exception as exc:
            if isinstance(exc,AssertionError):raise
        print('OK: aislamiento, permisos, pagos, claves, revocación, admin y WebSockets')
