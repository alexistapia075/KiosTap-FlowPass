"""FlowPass Simple V34: isolated HTTP smoke tests with no business data."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r"""
from fastapi.testclient import TestClient
from server import app

c = TestClient(app)
panel = c.get('/flowpass-panel')
assert panel.status_code == 200
assert 'fp-ui-v34 fp34-home-mode' in panel.text
assert 'FLOWPASS · SIMPLE V37' in panel.text
assert 'id="fp34-dashboard"' in panel.text
for path, media in (
    ('/flowpass_simple_v34.css', 'text/css'),
    ('/flowpass_simple_v34.js', 'application/javascript'),
    ('/flowpass_unified_shell_v22.js', 'application/javascript'),
):
    response = c.get(path)
    assert response.status_code == 200, (path, response.status_code)
    assert response.headers['content-type'].startswith(media), path
assert 'body.fp-ui-v34' in c.get('/flowpass_simple_v34.css').text
assert "fp34-home" in c.get('/flowpass_simple_v34.js').text
assert c.get('/api/health').status_code == 200
print('FLOWPASS_SIMPLE_V34_HTTP_OK')
"""

def test_flowpass_v34_assets_and_routes():
    with tempfile.TemporaryDirectory(prefix='flowpass-simple-v34-') as tmp:
        env = {**os.environ, 'MESA_DATA_DIR': tmp, 'MESA_PRODUCTION': '0',
               'MESA_ENABLE_DAILY_BACKUPS': '0'}
        result = subprocess.run(
            [sys.executable, '-c', SCENARIO],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=90
        )
        assert result.returncode == 0, result.stdout + '\n' + result.stderr
