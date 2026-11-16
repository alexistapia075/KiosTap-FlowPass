"""V28 smoke: local OCR assets are public, menu write API stays private."""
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
home=client.get('/')
assert home.status_code==200,home.text[:300]
assert 'no-store' in home.headers.get('cache-control','')
assert 'data-ui-revision="31"' in home.text
assert '/menu_ocr_free_v28.js?v=31-1' in home.text
assert '/premium_online.js?v=20261116-simple-v32-contrast1' in home.text
js=client.get('/menu_ocr_free_v28.js')
assert js.status_code==200
assert 'javascript' in js.headers.get('content-type','')
assert 'KiosTapMenuOCR' in js.text
assert 'https://cdn.jsdelivr.net/npm/tesseract.js@6.0.1/' in js.text
assert 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/' in js.text
assert '/api/businesses/' not in js.text,'The free OCR must not upload the menu'
ui=client.get('/premium_online.js')
assert ui.status_code==200
assert 'menu-free-ocr-form' in ui.text
assert 'analyzeFreeMenu(form)' in ui.text
assert 'Sin pagar por foto' not in ui.text or 'OCR gratis' in ui.text
css=client.get('/menu_import_v26.css')
assert css.status_code==200
assert '.kt-menu-free-ocr' in css.text
assert '.kt-menu-paid-advanced' in css.text
# Orders, licensed products and bulk-import writes still require authorization.
unauth=client.post('/api/businesses/unowned/products/import',json={
  'products':[{'name':'Producto','category':'Prueba','price_cents':100}]
})
assert unauth.status_code in (401,403),unauth.text
assert client.get('/api/health').status_code==200
print('FREE_OCR_V28_HTTP_ASSETS_AND_AUTH_OK')
"""

def test_free_ocr_assets_and_protected_menu_import():
    with tempfile.TemporaryDirectory(prefix='kiosk-free-ocr-v28-') as folder:
        env={**os.environ,'MESA_DATA_DIR':folder,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        env.pop('OPENAI_API_KEY',None)
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=90)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
