"""V25: validate the mobile cart assets and that server ordering remains private."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r"""
from fastapi.testclient import TestClient
from server import app

client=TestClient(app)
page=client.get('/')
assert page.status_code==200
assert 'no-store' in page.headers.get('cache-control','')
assert '/mobile_cart_v25.css?v=25' in page.text
assert '/premium_online.js?v=20261112-cart-v25' in page.text
assert 'data-ui-revision="25"' in page.text
css=client.get('/mobile_cart_v25.css')
assert css.status_code==200
assert css.headers['content-type'].startswith('text/css')
assert '#kt-mobile-cart-portal-v25' in css.text
js=client.get('/premium_online.js')
assert js.status_code==200
assert 'syncMobileCartPortal()' in js.text
assert 'data-op="checkout"' in js.text
assert 'updateCartVisibility(' in js.text
# A graphical cart must not loosen order authorization.
r=client.get('/api/businesses/not-my-tenant/orders')
assert r.status_code in (401,403,404),r.text
assert client.get('/api/health').status_code==200
print('MOBILE_CART_V25_HTTP_OK')
"""

def test_v25_mobile_cart_served_from_isolated_app():
    with tempfile.TemporaryDirectory(prefix='kios-mobile-cart-v25-') as td:
        env={**os.environ,'MESA_DATA_DIR':td,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=90)
        assert p.returncode==0, p.stdout+'\n'+p.stderr
