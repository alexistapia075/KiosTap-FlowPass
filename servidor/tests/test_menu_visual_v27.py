"""Visual import V27 isolated regression; no production DB or AI network calls."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
import base64
import io
import json
import os
from unittest.mock import patch
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject
from fastapi.testclient import TestClient
from server import app,connection
from menu_visual_import import (
    validate_visual_file, extract_visual_menu, normalize_extracted_rows,
    VisualMenuError, _plain_pdf_rows, _call_vision
)

def register(slug,email):
    c=TestClient(app)
    r=c.post('/api/register',headers={'X-KiosTap-Cookie-Auth':'1'},json={
        'business_name':'Carta de pruebas','slug':slug,'name':'Dueño',
        'email':email,'password':'DemoSecurePassword!2026',
        'template':'blank','accept_terms':True,'acknowledge_privacy':True,
    })
    assert r.status_code==201,r.text
    return c,r.json()['business_id'],{'X-CSRF-Token':c.cookies['kt_csrf']}

a,bid,csrf=register('vision-test-one','vision1@example.invalid')
b,other_bid,other_csrf=register('vision-test-other','vision2@example.invalid')
endpoint='/api/businesses/'+bid+'/products/visual-preview'
image=io.BytesIO()
Image.new('RGB',(600,460),'#d3f0df').save(image,format='PNG')
photo=image.getvalue()
assert validate_visual_file('menu.png',photo)['type']=='image'
for name,data in [('bad.txt',b'menu'),('falso.pdf',b'script'),('bad.jpg',b'bad')]:
    try:
        validate_visual_file(name,data)
    except VisualMenuError:pass
    else:assert False,name
try:validate_visual_file('huge.png',b'x'*(6*1024*1024+1))
except VisualMenuError as exc:assert exc.status==413
else:assert False

assert a.get('/api/businesses/'+bid+'/products/visual-capabilities').status_code==200
cap=a.get('/api/businesses/'+bid+'/products/visual-capabilities').json()
assert cap['visual_enabled'] is False and cap['pdf_text_enabled'] is True
assert TestClient(app).get('/api/businesses/'+bid+'/products/visual-capabilities').status_code==401
assert b.get('/api/businesses/'+bid+'/products/visual-capabilities').status_code==403
assert a.post(endpoint,data={'consent':'true'},files={'file':('menu.png',photo,'image/png')}).status_code==403
assert TestClient(app).post(endpoint,data={'consent':'true'},files={'file':('menu.png',photo,'image/png')}).status_code==401
assert a.post(endpoint,headers=csrf,files={'file':('menu.png',photo,'image/png')}).status_code==422
assert a.post('/api/businesses/'+other_bid+'/products/visual-preview',headers=csrf,data={'consent':'true'},
              files={'file':('menu.png',photo,'image/png')}).status_code==403
not_configured=a.post(endpoint,headers=csrf,data={'consent':'true'},
                      files={'file':('menu.png',photo,'image/png')})
assert not_configured.status_code==503,not_configured.text
assert 'OPENAI_API_KEY' in not_configured.text
mock_menu={
    'products':[
        {'name':'Café','category':'Bebidas','description':'Caliente','price':'45.00','confidence':'high'},
        {'name':'Torta','category':'Comidas','description':'','price':'','confidence':'low'},
        {'name':'Café','category':'Bebidas','description':'Caliente','price':'45','confidence':'medium'},
    ],
    'warnings':['Hay texto muy pequeño.'],
}
with patch('server.extract_visual_menu',return_value=(mock_menu,'ai_vision')):
    response=a.post(endpoint,headers=csrf,data={'consent':'true'},
                    files={'file':('menu.png',photo,'image/png')})
assert response.status_code==200,response.text
data=response.json()
assert data['saved'] is False
assert data['engine']=='ai_vision' and data['external_ai_used'] is True
assert data['total']==3 and data['ready_count']==1 and data['review_count']==1 and data['duplicate_count']==1,data
assert data['rows'][0]['include'] is True and data['rows'][0]['price_cents']==4500
assert data['rows'][1]['include'] is False and data['rows'][1]['price_cents'] is None
assert data['rows'][2]['status']=='duplicate' and data['rows'][2]['include'] is False
with connection() as con:
    assert con.execute('SELECT COUNT(*) FROM products WHERE business_id=?',(bid,)).fetchone()[0]==0

# Confirm only selected product, using existing atomic importer.
commit=a.post('/api/businesses/'+bid+'/products/import',headers=csrf,json={'products':[
    {'name':'Café','category':'Bebidas','description':'Caliente','price_cents':4500,'available':True}
]})
assert commit.status_code==201 and commit.json()['created']==1,commit.text
with connection() as con:
    assert con.execute('SELECT COUNT(*) FROM products WHERE business_id=?',(bid,)).fetchone()[0]==1
    assert con.execute('SELECT COUNT(*) FROM products WHERE business_id=?',(other_bid,)).fetchone()[0]==0

# A digital PDF is parsed locally when no API key is configured. Create a tiny
# document with genuine selectable text, without requiring reportlab.
writer=PdfWriter()
page=writer.add_blank_page(width=612,height=792)
font=DictionaryObject({
 NameObject('/Type'):NameObject('/Font'),
 NameObject('/Subtype'):NameObject('/Type1'),
 NameObject('/BaseFont'):NameObject('/Helvetica')
})
font_ref=writer._add_object(font)
page[NameObject('/Resources')]=DictionaryObject({
 NameObject('/Font'):DictionaryObject({NameObject('/F1'):font_ref})
})
stream=DecodedStreamObject()
stream.set_data(b'BT /F1 14 Tf 50 740 Td (BEBIDAS) Tj 0 -23 Td (Cafe Americano  50.00) Tj 0 -23 Td (Te de menta  35.00) Tj ET')
page[NameObject('/Contents')]=writer._add_object(stream)
buffer=io.BytesIO()
writer.write(buffer)
pdf_bytes=buffer.getvalue()
fileinfo=validate_visual_file('carta.pdf',pdf_bytes)
assert fileinfo['page_count']==1
local,engine=extract_visual_menu(fileinfo,key_override='')
assert engine=='pdf_text',local
assert any(item['price']=='50.00' for item in local['products']),local
pdf_result=a.post(endpoint,headers=csrf,data={'consent':'true'},
                  files={'file':('carta.pdf',pdf_bytes,'application/pdf')})
assert pdf_result.status_code==200,pdf_result.text
assert pdf_result.json()['engine']=='pdf_text' and pdf_result.json()['external_ai_used'] is False

# Model API is mocked: check that no data are saved by default and every
# response passes through schema-bound JSON, without exposing the API key.
def fake_open(req,timeout):
    assert req.full_url=='https://api.openai.com/v1/responses'
    assert req.headers.get('Authorization')=='Bearer fake-secret'
    assert timeout==45
    payload=json.loads(req.data.decode())
    assert payload['store'] is False
    assert payload['text']['format']['type']=='json_schema'
    assert payload['input'][0]['content'][1]['type']=='input_image'
    assert payload['input'][0]['content'][1]['image_url'].startswith('data:image/jpeg;base64,')
    output={'output':[{'type':'message','content':[{'type':'output_text',
            'text':json.dumps({'products':[mock_menu['products'][0]],'warnings':[]})}]}]}
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def read(self,max_bytes):return json.dumps(output).encode()
    return Response()
out,engine=extract_visual_menu(validate_visual_file('menu.png',photo),
                               key_override='fake-secret',opener=fake_open)
assert out['products'][0]['name']=='Café' and engine=='ai_vision'
assert a.get('/menu_import_v26.css').status_code==200
assert 'menu-visual-form' in a.get('/premium_online.js').text
assert a.get('/api/health').status_code==200
print('MENU_VISUAL_V27_ISOLATED_OK')
"""

def test_visual_pdf_image_ownership_preview_no_write_and_mocked_vision():
    with tempfile.TemporaryDirectory(prefix='kios-visual-v27-') as td:
        env={**os.environ, 'MESA_DATA_DIR':td, 'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        env.pop('OPENAI_API_KEY',None)
        result=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                              capture_output=True,text=True,timeout=100)
        assert result.returncode==0,result.stdout+'\n'+result.stderr
