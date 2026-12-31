"""Regression QR V20: public tenant branding, CSS routes, and no private data leakage.
Runs against a fresh temporary SQLite database; never touches live businesses.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO = r"""
import io, json
from PIL import Image
from fastapi.testclient import TestClient
from server import app

def register(slug, email):
    client = TestClient(app)
    response = client.post('/api/register', headers={'X-KiosTap-Cookie-Auth':'1'}, json={
       'business_name':slug.title(), 'slug':slug, 'name':'Owner',
       'email':email, 'password':'SafePassword!2026',
       'template':'blank', 'accept_terms':True, 'acknowledge_privacy':True
    })
    assert response.status_code == 201, response.text
    return client,response.json()['business_id']

a,bid = register('guest-a', 'guest-a@sample.invalid')
b,other = register('guest-b', 'guest-b@sample.invalid')
img = io.BytesIO()
Image.new('RGB',(800,500),'#7cccae').save(img,'PNG')
raw = img.getvalue()
csrf = {'X-CSRF-Token':a.cookies['kt_csrf']}
widget_url='/api/businesses/'+bid+'/menu-widgets'
widgets={'order':['rewards','cover'],'featured':[]}
assert b.post(widget_url,headers={'X-CSRF-Token':b.cookies['kt_csrf']},json=widgets).status_code in (403,404)
other_product=b.post('/api/businesses/'+other+'/products', headers={'X-CSRF-Token':b.cookies['kt_csrf']},
 json={'name':'Agua','category':'Bebidas','price_cents':2500,'available':True,'extras':[]})
assert other_product.status_code==201,other_product.text
assert a.post(widget_url,headers=csrf,json=dict(widgets,featured=[other_product.json()['id']])).status_code==422
assert a.post(widget_url,headers=csrf,json=dict(widgets,order=['columns'])).status_code==422
tile=dict(x=0,y=0,w=1,h=2)
custom=dict(widgets,layout={'cover':tile,'rewards':dict(tile,x=1)},floating={'sound':tile})
assert a.post(widget_url,headers=csrf,json=custom).status_code==200
assert json.loads(a.get('/api/me').json()['businesses'][0]['menu_widgets'])==custom
for bad in [dict(custom,layout={'rewards':tile,'cover':tile}),dict(custom,floating={'cart':dict(tile,x=7,w=2)}),dict(custom,floating={'sound':dict(tile,h=0)}),dict(custom,floating={'unknown':tile})]:
    assert a.post(widget_url,headers=csrf,json=bad).status_code==422
assert a.post(widget_url,headers=csrf,json=widgets).status_code==200
assert json.loads(a.get('/api/me').json()['businesses'][0]['menu_widgets'])==widgets
cover = a.post('/api/businesses/'+bid+'/hero',
  headers=csrf, files={'file':('cover.png',raw,'image/png')})
logo = a.post('/api/businesses/'+bid+'/logo',
  headers=csrf, files={'file':('logo.png',raw,'image/png')})
assert cover.status_code==200,cover.text
assert logo.status_code==200,logo.text
pub = TestClient(app)
preview=pub.get('/menu-preview?embed=1&shop=guest-a')
assert preview.status_code==200 and 'showMenuDraft' in preview.text
assert preview.headers['x-frame-options']=='SAMEORIGIN'
assert pub.get('/menu-preview').headers['x-frame-options']=='DENY'
assert pub.get('/pedido/guest-a?embed=1').headers['x-frame-options']=='DENY'
menu = pub.get('/api/public/guest-a')
assert menu.status_code==200,menu.text
j=menu.json()
assert j['business']['hero_image']==cover.json()['url']
assert j['business']['logo']==logo.json()['url']
assert json.loads(j['business']['menu_widgets'])==widgets
assert pub.get('/api/public/guest-b').json()['business']['menu_widgets'] is None
assert j['business']['name']=='Guest-A'
assert j['business']['slug']=='guest-a'
assert 'business_id' not in j['business']
assert 'users' not in j
assert pub.get('/api/public/guest-b').json()['business']['hero_image'] is None
assert pub.get(cover.json()['url']).status_code==200
for page,css in [('/pedido/guest-a','/customer_qr_v20.css'),('/platform/console','/control_drawer_v20.css')]:
    response=pub.get(page)
    assert response.status_code==200,response.text
    assert css+'?v=' in response.text  # Cache version may increase without changing route
    style=pub.get(css)
    assert style.status_code==200,style.text
    assert 'text/css' in style.headers['content-type']
qr=pub.get('/pedido/guest-a').text
assert 'kt-v2-menu-intro' in qr and 'safeAsset(b.logo' in qr and 'esc(b.name)' in qr and 'kt-cart-fab' in qr
assert 'data-action="cart-close"' in qr
assert 'kt-mode-dialog' in qr and 'data-action="mode-select"' in qr
assert 'data-mode="here"' in qr and 'data-mode="takeout"' in qr
assert 'modeChosen' in qr and 'kt49-category-indicator' in qr
assert 'function animateCartFly' in qr
guest_css=pub.get('/customer_qr_v20.css').text
assert '.kt-mode-dialog' in guest_css and '.kt49-category-indicator' in guest_css
assert '.kt-cart-flyer' in guest_css and 'prefers-reduced-motion:reduce' in guest_css
assert "guest-pilot-warning" in qr and "d.mode==='production'" in qr
control=pub.get('/platform/console').text
assert 'id="kt-control-toggle"' in control
assert 'id="kt-control-close"' in control
assert 'aria-expanded="false"' in control
assert 'kiostap-logo-official-64.png' in control
print('QR_V20_PUBLIC_BRANDING_AND_SHELL_OK')
"""

def test_customer_qr_brand_and_admin_drawer():
    with tempfile.TemporaryDirectory(prefix='kiostap-qr-v20-') as data:
        env = {**os.environ,'MESA_DATA_DIR':data,
               'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
        result = subprocess.run(
            [sys.executable,'-c',SCENARIO],
            cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
        assert result.returncode==0, result.stdout+'\n'+result.stderr
