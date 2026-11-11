"""V24: verify public HTML is not cached by Safari and build label matches."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r"""
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)
pages = {
    '/': 'data-ui-revision="24"',
    '/cloud': 'data-ui-revision="24"',
    '/planes': 'data-ui-revision="24"',
    '/flowpass-panel': 'data-ui-revision="24"',
    '/flowpass-reservar/no-real-business': 'data-kt-surface="booking"',
}
for url, marker in pages.items():
    r = client.get(url)
    assert r.status_code == 200, (url, r.text[:280])
    assert 'no-store' in r.headers.get('cache-control',''), (url, r.headers)
    assert marker in r.text, (url, marker)
for url in ['/pedido/no-real-business', '/espera/no-real-business']:
    r = client.get(url)
    assert r.status_code == 200, (url, r.text[:280])
    assert 'no-store' in r.headers.get('cache-control',''), (url, r.headers)
operator = client.get('/').text
assert '/premium_online.js?v=20261111-first-tap-v24' in operator
assert 'KiosTap V24' in client.get('/premium_online.js').text
flowpass = client.get('/flowpass-panel').text
assert 'FLOWPASS · CRYSTALS · V24' in flowpass
assert 'financeLoadSequence' in flowpass
assert 'existingTabs' in flowpass
assert client.get('/api/health').status_code == 200
print('SAFARI_FIRST_TAP_V24_HTTP_OK')
"""

def test_v24_no_cached_html_and_server_health():
    with tempfile.TemporaryDirectory(prefix='kios-v24-safari-') as tmp:
        env = {**os.environ, 'MESA_DATA_DIR': tmp,
               'MESA_PRODUCTION': '0', 'MESA_ENABLE_DAILY_BACKUPS': '0'}
        p = subprocess.run([sys.executable, '-c', SCENARIO], cwd=ROOT, env=env,
                           text=True, capture_output=True, timeout=90)
        assert p.returncode == 0, p.stdout + '\n' + p.stderr
