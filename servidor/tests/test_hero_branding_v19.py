"""Non-destructive tenant branding regression; every run uses a temporary SQLite database."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r'''
import io
from PIL import Image
from fastapi.testclient import TestClient
from server import app, connection

def register(slug, email):
    client = TestClient(app)
    response = client.post('/api/register', headers={'X-KiosTap-Cookie-Auth': '1'}, json={
        'business_name': slug.title(), 'slug': slug, 'name': 'Owner',
        'email': email, 'password': 'DemoSecurePassword!2026',
        'template': 'blank', 'accept_terms': True, 'acknowledge_privacy': True
    })
    assert response.status_code == 201, response.text
    return client, response.json()['business_id']

def image_bytes():
    memory = io.BytesIO()
    Image.new('RGB', (1450, 950), '#b6dcc5').save(memory, 'PNG')
    return memory.getvalue()

first, bid = register('cover-first', 'first@sample.invalid')
second, second_bid = register('cover-second', 'second@sample.invalid')
headers = {'X-CSRF-Token': first.cookies['kt_csrf']}
payload = image_bytes()

# Initial migration only adds a nullable column; existing records remain intact.
with connection() as con:
    assert 'hero_image' in {row['name'] for row in con.execute('PRAGMA table_info(businesses)')}
    count = con.execute('SELECT COUNT(*) FROM businesses').fetchone()[0]
    assert count == 2
    assert con.execute('SELECT hero_image FROM businesses WHERE id=?', (bid,)).fetchone()['hero_image'] is None

assert first.post('/api/businesses/'+bid+'/hero', files={
    'file': ('cover.png', payload, 'image/png')
}).status_code == 403, 'CSRF protection must cover multipart upload'
assert TestClient(app).post('/api/businesses/'+bid+'/hero', files={
    'file': ('cover.png', payload, 'image/png')
}).status_code == 401

result = first.post('/api/businesses/'+bid+'/hero', headers=headers, files={
    'file': ('cover.png', payload, 'image/png')
})
assert result.status_code == 200, result.text
uri = result.json()['url']
assert uri.startswith('/uploads/'+bid+'/hero-') and uri.endswith('.webp')
asset = first.get(uri)
assert asset.status_code == 200, asset.text
with Image.open(io.BytesIO(asset.content)) as decoded:
    assert decoded.format == 'WEBP'
    assert decoded.width <= 1800 and decoded.height <= 1000

mine = first.get('/api/me').json()['businesses']
assert len(mine) == 1 and mine[0]['hero_image'] == uri
logo_upload = first.post('/api/businesses/'+bid+'/logo', headers=headers, files={
    'file': ('brand.png', payload, 'image/png')
})
assert logo_upload.status_code == 200, logo_upload.text
assert logo_upload.json()['url'].startswith('/uploads/'+bid+'/logo-')
assert first.get('/api/me').json()['businesses'][0]['logo'] == logo_upload.json()['url']
assert first.get(logo_upload.json()['url']).status_code == 200
assert first.post('/api/businesses/'+second_bid+'/logo', headers=headers, files={
    'file': ('brand.png', payload, 'image/png')
}).status_code == 403
other = second.get('/api/me').json()['businesses']
assert len(other) == 1 and other[0]['hero_image'] is None

# A business owner cannot upload or remove a competing tenant's image.
assert first.post('/api/businesses/'+second_bid+'/hero', headers=headers, files={
    'file': ('cover.png', payload, 'image/png')
}).status_code == 403
assert first.delete('/api/businesses/'+second_bid+'/hero', headers=headers).status_code == 403
assert first.get('/api/me').json()['businesses'][0]['hero_image'] == uri

invalid = first.post('/api/businesses/'+bid+'/hero', headers=headers, files={
    'file': ('fake.jpg', b'<script>no image</script>', 'image/jpeg')
})
assert invalid.status_code == 400, invalid.text
oversized = first.post('/api/businesses/'+bid+'/hero', headers=headers, files={
    'file': ('big.png', b'x' * (4*1024*1024 + 1), 'image/png')
})
assert oversized.status_code == 413, oversized.text
assert first.get('/api/me').json()['businesses'][0]['hero_image'] == uri

# Apply iPhone/JPEG orientation before removing EXIF metadata in stored cover.
rotated = io.BytesIO()
jpeg = Image.new('RGB', (120, 60), '#8a5eaa')
metadata = jpeg.getexif()
metadata[274] = 6  # Rotate 90 degrees clockwise.
jpeg.save(rotated, format='JPEG', exif=metadata)
second_upload = second.post('/api/businesses/'+second_bid+'/hero', headers={
    'X-CSRF-Token': second.cookies['kt_csrf']
}, files={'file': ('iphone.jpg', rotated.getvalue(), 'image/jpeg')})
assert second_upload.status_code == 200, second_upload.text
with Image.open(io.BytesIO(second.get(second_upload.json()['url']).content)) as oriented:
    assert (oriented.width, oriented.height) == (60, 120), 'EXIF orientation must be applied'
    assert not oriented.getexif(), 'EXIF metadata should not survive re-encoding'

# Replacing the picture updates only this business; deleted image is not resurrected.
replacement = first.post('/api/businesses/'+bid+'/hero', headers=headers, files={
    'file': ('second.png', payload, 'image/png')
})
assert replacement.status_code == 200, replacement.text
new_uri = replacement.json()['url']
assert new_uri != uri
assert first.get(uri).status_code == 404
assert first.get(new_uri).status_code == 200
assert first.delete('/api/businesses/'+bid+'/hero', headers=headers).status_code == 200
assert first.get('/api/me').json()['businesses'][0]['hero_image'] is None
assert first.get(new_uri).status_code == 404

with connection() as con:
    assert con.execute('SELECT COUNT(*) FROM businesses').fetchone()[0] == 2
    events = [row['action'] for row in con.execute(
        "SELECT action FROM audit WHERE business_id=? AND action LIKE 'hero_%'", (bid,))]
    assert events == ['hero_updated', 'hero_updated', 'hero_removed'], events
print('HERO_BRANDING_TENANT_ISOLATION_OK')
'''

def test_tenant_hero_upload_replace_and_delete():
    with tempfile.TemporaryDirectory(prefix='kiostap-hero-v19-') as root:
        env = {**os.environ, 'MESA_DATA_DIR': root,
               'MESA_PRODUCTION': '0', 'MESA_ENABLE_DAILY_BACKUPS': '0'}
        result = subprocess.run(
            [sys.executable, '-c', SCENARIO], cwd=ROOT, env=env,
            capture_output=True, text=True, timeout=90,
        )
        assert result.returncode == 0, result.stdout + '\n' + result.stderr
