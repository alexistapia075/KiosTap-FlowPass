"""KiosTap Simple V39: root and simple are daily defaults; /classic is fallback."""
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
root=c.get('/')
simple=c.get('/simple')
cloud=c.get('/cloud')
classic=c.get('/classic')
assert all(x.status_code==200 for x in [root,simple,cloud,classic])
assert root.text==simple.text==cloud.text==classic.text,'Same binary and backend; pathname controls classic fallback'
assert 'data-ui-revision="68"' in root.text
assert 'no-store' in simple.headers.get('cache-control','')
assert '/kiostap_simple_v32.css?v=45-nfc' in simple.text
js=c.get('/premium_online.js')
assert js.status_code==200
assert "const SIMPLE_MODE=location.pathname!=='/classic'" in js.text
css=c.get('/kiostap_simple_v32.css')
assert css.status_code==200
assert css.headers['content-type'].startswith('text/css')
assert 'body.kt-simple-v32' in css.text
assert not css.text.lstrip().startswith('body{'),'CSS must be scoped'
assert c.get('/api/businesses/other-tenant/orders').status_code in (401,403,404)
assert c.get('/api/health').status_code==200
print('SIMPLE_WORKSPACE_V32_HTTP_OK')
"""


def test_simple_workspace_uses_existing_protected_backend():
    with tempfile.TemporaryDirectory(prefix='kios-simple-v32-') as tmp:
        env={**os.environ,'MESA_DATA_DIR':tmp,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=90)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
