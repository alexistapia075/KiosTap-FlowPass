"""KiosTap V26: isolated end-to-end import tests; production database untouched."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCENARIO=r"""
import io
from openpyxl import Workbook
from fastapi.testclient import TestClient
from server import app,connection

def owner(slug,email):
    c=TestClient(app)
    result=c.post('/api/register',headers={'X-KiosTap-Cookie-Auth':'1'},json={
        'business_name':'Menú de Pruebas', 'slug':slug,'name':'Dueño',
        'email':email,'password':'SecureDemoPassword!2026','template':'blank',
        'accept_terms':True,'acknowledge_privacy':True})
    assert result.status_code==201,result.text
    return c,result.json()['business_id'],{'X-CSRF-Token':c.cookies['kt_csrf']}

first,bid,csrf=owner('import-first','import1@example.invalid')
second,other_bid,other_csrf=owner('import-other','import2@example.invalid')
preview_url='/api/businesses/'+bid+'/products/import-preview'
commit_url='/api/businesses/'+bid+'/products/import'
existing=first.post('/api/businesses/'+bid+'/products',headers=csrf,json={
    'name':'Café','category':'Bebidas','price_cents':5000,'description':'Original'})
assert existing.status_code==201,existing.text

csv=(
    '\ufeffNombre,Categoría,Precio,Descripción,Disponible\n'
    'Café,Bebidas,50.00,Duplicado,Sí\n'
    'Torta,Comidas,85.00,Especial,Sí\n'
    'Jugo,Bebidas,35.50,Naranja,No\n'
    'Sopa,Comidas,invalido,Prueba,Sí\n'
).encode('utf-8')
files={'file':('menu.csv',csv,'text/csv')}
assert first.post(preview_url,files=files).status_code==403,'CSRF must protect preview'
assert TestClient(app).post(preview_url,files=files).status_code==401
assert first.post('/api/businesses/'+other_bid+'/products/import-preview',headers=csrf,files=files).status_code==403
assert first.post('/api/businesses/'+other_bid+'/products/import',headers=csrf,json={
    'products':[{'name':'Hacker','category':'Comidas','price_cents':500}]
}).status_code==403
assert first.post(preview_url,headers=csrf,files={'file':('bad.bin',b'bad','application/octet-stream')}).status_code==400
assert first.post(preview_url,headers=csrf,files={'file':('huge.csv',b'a'* (2*1024*1024+1),'text/csv')}).status_code==400
response=first.post(preview_url,headers=csrf,files=files)
assert response.status_code==200,response.text
body=response.json()
assert body['total']==4,body
assert body['duplicate_count']==1,body
assert body['error_count']==1,body
assert body['ready_count']==2,body
assert {p['name'] for p in body['products']}=={'Torta','Jugo'}
assert next(p for p in body['products'] if p['name']=='Jugo')['available'] is False
with connection() as con:
    assert con.execute('SELECT COUNT(*) FROM products WHERE business_id=?',(bid,)).fetchone()[0]==1,'Preview must not write'
# An invalid second row must prevent the entire commit: Pydantic validates before inserting.
invalid_commit=first.post(commit_url,headers=csrf,json={'products':[
    body['products'][0],{'name':'Bad price','category':'Comidas','price_cents':-1}]})
assert invalid_commit.status_code==422,invalid_commit.text
with connection() as con:
    assert con.execute('SELECT COUNT(*) FROM products WHERE business_id=?',(bid,)).fetchone()[0]==1
assert first.post(commit_url,json={'products':body['products']}).status_code==403
commit=first.post(commit_url,headers=csrf,json={'products':body['products']})
assert commit.status_code==201,commit.text
assert commit.json()['created']==2,commit.json()
again=first.post(commit_url,headers=csrf,json={'products':body['products']})
assert again.status_code==201 and again.json()['created']==0 and again.json()['skipped_duplicate']==2
with connection() as con:
    records=con.execute('SELECT name,category,description,price_cents,available FROM products WHERE business_id=? ORDER BY name',(bid,)).fetchall()
    assert len(records)==3,[(r['name']) for r in records]
    coffee=next(r for r in records if r['name']=='Café')
    assert coffee['description']=='Original','Existing products must not be replaced'
    juice=next(r for r in records if r['name']=='Jugo')
    assert juice['price_cents']==3550 and juice['available']==0
    events=[r['action'] for r in con.execute('SELECT action FROM audit WHERE business_id=?',(bid,))]
    assert 'menu_bulk_import' in events
    assert con.execute('SELECT COUNT(*) FROM products WHERE business_id=?',(other_bid,)).fetchone()[0]==0

paste=first.post(preview_url,headers=csrf,data={'text':'Ensalada | Comidas | 75 | Fresca\nAgua | Bebidas | 25'})
assert paste.status_code==200,paste.text
assert paste.json()['ready_count']==2,paste.json()
short=first.post(preview_url,headers=csrf,data={'text':'Nuevo producto | 19.50'})
assert short.status_code==200 and short.json()['products'][0]['category']=='General'
assert first.post(preview_url,headers=csrf,data={'text':'X | Bebidas | -50'}).json()['error_count']==1
too_many='\n'.join('Menú '+str(n)+' | Bebidas | 12' for n in range(201))
assert first.post(preview_url,headers=csrf,data={'text':too_many}).status_code==400
xlsx=io.BytesIO()
book=Workbook()
ws=book.active
ws.append(['Nombre','Categoría','Precio','Descripción','Disponible'])
ws.append(['Té','Bebidas',29.5,'Con menta','Sí'])
ws.append(['Hotcakes','Desayunos',65,'Con fruta','No'])
book.save(xlsx)
excel=first.post(preview_url,headers=csrf,files={'file':('menu.xlsx',xlsx.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
assert excel.status_code==200,excel.text
assert excel.json()['ready_count']==2,excel.json()
assert next(p for p in excel.json()['products'] if p['name']=='Hotcakes')['available'] is False
assert first.get('/menu_import_v26.css').status_code==200
assert '/menu_import_v26.css?v=26' in first.get('/').text
assert first.get('/api/health').status_code==200
print('BULK_MENU_IMPORT_V26_OK')
"""

def test_bulk_menu_preview_excel_csv_atomic_import_and_tenant_isolation():
    with tempfile.TemporaryDirectory(prefix='kiostap-import-v26-') as d:
        env={**os.environ,'MESA_DATA_DIR':d,'MESA_PRODUCTION':'0',
             'MESA_ENABLE_DAILY_BACKUPS':'0'}
        p=subprocess.run([sys.executable,'-c',SCENARIO],cwd=ROOT,env=env,
                         capture_output=True,text=True,timeout=100)
        assert p.returncode==0,p.stdout+'\n'+p.stderr
