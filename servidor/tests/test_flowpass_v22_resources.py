"""FlowPass V22 smoke tests run against isolated empty SQLite; never production."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
from fastapi.testclient import TestClient
from server import app
client=TestClient(app)
for file,ctype in [('/flowpass_unified_shell_v22.css','text/css'),('/flowpass_unified_shell_v22.js','javascript')]:
    response=client.get(file)
    assert response.status_code==200,(file,response.text)
    assert ctype in response.headers['content-type']
pages=['/flowpass-panel','/flowpass/demo-invalid','/flowpass-reservar/demo-invalid']
for path in pages:
    response=client.get(path)
    assert response.status_code==200,(path,response.text[:200])
    if path=='/flowpass-panel':
        assert '<style>/* flowpass_unified_shell_v22.css */' in response.text
    elif path.startswith('/flowpass-reservar/'):
        assert 'data-kt-surface="booking"' in response.text and 'data-booking-ui=' in response.text
    else:
        assert '/flowpass_unified_shell_v22.css?v=22' in response.text
    assert 'data-kt-surface=' in response.text
p=client.get('/flowpass-panel').text
assert p.count('id="fp21-menu-toggle"')==1
assert p.count('id="fp22-nav"')==1
assert p.count('id="queue-toggle"')==1
assert p.count('id="refresh"')==1
assert p.count('id="business"')==1
assert '<script>/* flowpass_unified_shell_v22.js */' in p
assert 'class="fp22-topbar"' in p
assert 'class="top fp22-hero"' in p
from html.parser import HTMLParser
class ShellTags(HTMLParser):
    def handle_starttag(self, tag, attrs):
        assert ('data-prism-theme','flowpass') not in attrs, tag
ShellTags().feed(p)
# The backend is still authoritative for membership and license checks.
unauth=client.get('/api/flowpass/businesses/unauthorized-company')
assert unauth.status_code in (401,403,404),unauth.text
print('FLOWPASS_V22_ISOLATED_ROUTES_OK')
"""

def test_flowpass_shell_v22_served_and_business_auth_unchanged():
    with tempfile.TemporaryDirectory(prefix='flowpass-v22-') as td:
        env={**os.environ,'MESA_DATA_DIR':td,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                              capture_output=True,text=True,timeout=90)
        assert result.returncode==0, result.stdout+'\n'+result.stderr
