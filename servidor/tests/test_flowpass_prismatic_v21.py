"""Isolated HTTP regression: FlowPass V21 visuals and brand resources.
No real users, orders, or production database are accessed.
"""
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
asset_paths=['/brand_contrast_v21.js','/brand_contrast_v21.css',
             '/flowpass_prismatic_v21.js','/flowpass_prismatic_v21.css']
for path in asset_paths:
    result=c.get(path)
    assert result.status_code==200,(path,result.text)
    expect='javascript' if path.endswith('.js') else 'css'
    assert expect in result.headers.get('content-type','')
pages={
 '/':'/brand_contrast_v21.js?v=21',
 '/pedido/fake-business':'/brand_contrast_v21.css?v=21',
 '/flowpass-panel':'/flowpass_prismatic_v21.css?v=21',
 '/flowpass/fake-business':'/flowpass_prismatic_v21.css?v=21',
 '/flowpass-reservar/fake-business':'/flowpass_prismatic_v21.css?v=21'
}
for url,link in pages.items():
    r=c.get(url)
    assert r.status_code==200,(url,r.text[:250])
    assert link in r.text,(url,link)
assert 'id="fp21-menu-toggle"' in c.get('/flowpass-panel').text
# Invalid demo slugs must not expose someone else's business details through these static pages.
assert c.get('/api/flowpass/public/fake-business').status_code in (403,404)
print('FLOWPASS_PRISMATIC_V21_API_OK')
"""

def test_public_css_and_flowpass_pages():
    with tempfile.TemporaryDirectory(prefix='kiostap-flowpass-v21-') as root:
        env={**os.environ,'MESA_DATA_DIR':root,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                              capture_output=True,text=True,timeout=90)
        assert result.returncode==0,result.stdout+'\n'+result.stderr
