"""KiosTap V38: HTTP smoke test for both real login entry points and static CSS."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
from fastapi.testclient import TestClient
from server import app

c=TestClient(app)
for route in ('/','/simple'):
 response=c.get(route)
 assert response.status_code==200,(route,response.status_code)
 assert '/kiostap_login_v38.css?v=40' in response.text
 assert '/premium_online.js?v=20261116-brand-v40' in response.text
 assert '/visual_experience_v3.js?v=40-contrast' in response.text
 assert 'no-store' in response.headers.get('cache-control','')
css=c.get('/kiostap_login_v38.css')
assert css.status_code==200
assert css.headers['content-type'].startswith('text/css')
assert '.kt38-auth-shell' in css.text
assert '@media(max-width:480px)' in css.text
js=c.get('/premium_online.js')
assert js.status_code==200
assert "function displayAuth()" in js.text
assert 'id="login-form"' in js.text
assert 'name="otp"' in js.text
assert 'data-op="auth-password-toggle"' in js.text
assert c.get('/api/health').status_code==200
print('KIOSTAP_LOGIN_V38_HTTP_OK')
"""

def test_login_glass_routes_and_resources():
    with tempfile.TemporaryDirectory(prefix='kios-login-v38-') as tmp:
        env={**os.environ,'MESA_DATA_DIR':tmp,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        r=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,
                         env=env,capture_output=True,text=True,timeout=90)
        assert r.returncode==0,r.stdout+'\n'+r.stderr
