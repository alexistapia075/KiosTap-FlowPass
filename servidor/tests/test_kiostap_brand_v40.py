"""V40: public icons and PWA metadata use the actual logo in the repository."""
import os, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from server import app

client=TestClient(app)
home=client.get('/')
assert home.status_code==200
assert '/kiostap-icon-32.png?v=40' in home.text
assert '/apple-touch-icon.png?v=40' in home.text
assert '/favicon.ico?v=40' in home.text
assert '/kiostap_login_v38.css?v=40' in home.text
manifest=client.get('/manifest.webmanifest')
assert manifest.status_code==200
m=manifest.json()
assert m['short_name']=='KiosTap'
assert m['start_url']=='/'
assert any(x['purpose']=='maskable' for x in m['icons'])
for size in [32,48,180,192,512]:
 resp=client.get(f'/kiostap-icon-{size}.png')
 assert resp.status_code==200,(size,resp.status_code,resp.text[:60])
 assert resp.headers['content-type'].startswith('image/png')
 assert resp.content[:8]==b'\x89PNG\r\n\x1a\n'
 with Image.open(BytesIO(resp.content)) as im:
  assert im.size==(size,size)
  assert im.getpixel((size//2,size//2))!=im.getpixel((0,0)),f'Logo is blank at {size}px'
mask=client.get('/kiostap-icon-maskable-512.png')
assert mask.status_code==200
with Image.open(BytesIO(mask.content)) as im:
 assert im.size==(512,512)
assert client.get('/apple-touch-icon.png').status_code==200
assert client.get('/icon-192.png').status_code==200
favicon=client.get('/favicon.ico')
assert favicon.status_code==200
assert favicon.headers['content-type'].startswith('image/x-icon')
assert favicon.content[:4]==b'\x00\x00\x01\x00'
assert client.get('/kiostap-icon-999.png').status_code==404
assert client.get('/api/health').status_code==200
print('KIOSTAP_V40_HTTP_LOGO_ICONS_OK')
"""

def test_login_and_install_brand_icons():
    with tempfile.TemporaryDirectory(prefix='kt-brand-v40-') as d:
        env={**os.environ,'MESA_DATA_DIR':d,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        proc=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                            capture_output=True,text=True,timeout=90)
        assert proc.returncode==0,proc.stdout+'\n'+proc.stderr
