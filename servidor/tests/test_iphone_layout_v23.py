"""V23: isolated smoke test of mobile resources and unchanged API boundaries."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
from fastapi.testclient import TestClient
from server import app

client=TestClient(app)
asset=client.get('/iphone_layout_v23.css')
assert asset.status_code==200,asset.text[:300]
assert asset.headers['content-type'].startswith('text/css')
for url in ['/', '/planes', '/flowpass-panel']:
    r=client.get(url)
    assert r.status_code==200,(url,r.text[:150])
    marker='<style>/* iphone_layout_v23.css */' if url=='/flowpass-panel' else '/iphone_layout_v23.css?v=24'
    assert marker in r.text,url
panel=client.get('/flowpass-panel').text
assert 'finNav.after(planLink)' in panel
assert 'id="fp21-menu-toggle"' in panel
assert 'id="queue-toggle"' in panel
premium=client.get('/').text
assert '/visual_feedback_v4.js' in premium
assert '/premium_online.js' in premium
# Private finance data stays under authenticated APIs; no permissions were
# loosened to support the new UI.
response=client.get('/api/flowpass/businesses/no-access')
assert response.status_code in (401,403,404),response.text
print('IPHONE_LAYOUT_V23_HTTP_OK')
"""

def test_v23_css_and_pages_in_empty_tenant_db():
    with tempfile.TemporaryDirectory(prefix='kiostap-v23-mobile-') as data:
        env={**os.environ,'MESA_DATA_DIR':data,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=90)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
