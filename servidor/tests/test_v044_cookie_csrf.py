"""Browser cookie security and CSRF regression in a fresh isolated database."""
import os,sys,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r'''
from fastapi.testclient import TestClient
from server import app
from fastapi.websockets import WebSocketDisconnect
c=TestClient(app)
h={'X-KiosTap-Cookie-Auth':'1'}
r=c.post('/api/register',headers=h,json={'business_name':'Demo Local','slug':'demo-local','name':'Propietario','email':'owner@example.invalid','password':'VerySecurePassword!22','template':'blank','accept_terms':True,'acknowledge_privacy':True})
assert r.status_code==201,r.text
assert r.json()['token']=='cookie-session',r.text
assert 'HttpOnly' in r.headers.get('set-cookie','')
assert len(c.cookies.get('kt_session',''))>30
assert len(c.cookies.get('kt_csrf',''))==64
bid=r.json()['business_id']
assert c.get('/api/me').status_code==200
assert TestClient(app).get('/api/me').status_code==401
payload={'accept_terms':True,'acknowledge_privacy':True}
assert c.post('/api/legal/accept',json=payload).status_code==403
assert c.post('/api/legal/accept',json=payload,headers={'X-CSRF-Token':'wrong'}).status_code==403
csrf=c.cookies['kt_csrf']
assert c.post('/api/legal/accept',json=payload,headers={'X-CSRF-Token':csrf,'Origin':'http://evil.invalid'}).status_code==403
assert c.post('/api/legal/accept',json=payload,headers={'X-CSRF-Token':csrf,'Origin':'http://testserver'}).status_code==200
# A same-origin socket authenticates with its cookie, not a token supplied by JS.
with c.websocket_connect('/api/live/'+bid,headers={'Origin':'http://testserver'}) as ws:
 ws.send_json({'token':'cookie-session'})
 result=ws.receive_json()
 assert result['type']=='connected',result
assert c.post('/api/logout',headers={'X-CSRF-Token':csrf}).status_code==200
assert c.get('/api/me').status_code==401
assert 'kt_session' not in c.cookies
# HTTP page serves browser cookie script before legacy application code.
p=c.get('/')
assert p.status_code==200 and '/cookie_auth_v044.js' in p.text
js=c.get('/cookie_auth_v044.js')
assert js.status_code==200 and 'X-CSRF-Token' in js.text
print('COOKIE_CSRF_V044_OK')
'''
def test_cookie_csrf_websocket_and_logout():
    with tempfile.TemporaryDirectory(prefix='kios-cookie-v044-') as d:
        env={**os.environ,'MESA_DATA_DIR':d,'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
        r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,capture_output=True,text=True,timeout=75)
        assert r.returncode==0,r.stdout+'\n'+r.stderr
