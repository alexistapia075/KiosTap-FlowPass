"""Comprobaciones de recuperación de pedidos y respaldo atómico de v0.9.4."""
import os
import sys
import tempfile
import sqlite3
import zipfile
from pathlib import Path
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backup_manager import create_backup, inspect_archive

with tempfile.TemporaryDirectory(prefix='mesa-v094-') as tmp:
    root=Path(tmp)
    os.environ['MESA_DATA_DIR']=str(root/'data')
    os.environ['MESA_ENABLE_DAILY_BACKUPS']='0'
    import server
    with TestClient(server.app) as c:
        def call(path, method='GET', payload=None, token=None):
            h={'Authorization':'Bearer '+token} if token else {}
            return c.request(method,'/api'+path,json=payload,headers=h)
        def register(slug, email):
            r=call('/register','POST',{'business_name':slug,'slug':slug,'name':'Dueño de pruebas','email':email,'password':'ClaveDePruebaMuySegura2026!', 'template':'cafe'})
            assert r.status_code==201,r.text
            return r.json()
        a=register('mesa-piloto-94','owner094a@example.test')
        b=register('mesa-piloto-95','owner094b@example.test')
        bid=a['business_id']; tok=a['token']
        product=call('/businesses/'+bid+'/products',token=tok).json()['products'][0]
        client_key='v094-unica-orden-000000001'
        endpoint='/businesses/'+bid+'/orders'
        payload={'client_key':client_key,'lines':[{'product_id':product['id'],'quantity':2}], 'mode':'here'}
        missing=call(endpoint+'/by-client-key/'+client_key,token=tok)
        assert missing.status_code==200 and missing.json()['found'] is False
        created=call(endpoint,'POST',payload,tok)
        assert created.status_code==200,created.text
        oid=created.json()['order']['id']
        looked=call(endpoint+'/by-client-key/'+client_key,token=tok)
        assert looked.status_code==200 and looked.json()['order']['id']==oid
        repeated=call(endpoint,'POST',payload,tok)
        assert repeated.status_code==200 and repeated.json()['order']['id']==oid
        assert call(endpoint+'/by-client-key/'+client_key,token=b['token']).status_code==403
        employee=call('/businesses/'+bid+'/staff','POST',{'name':'Caja Demo','email':'caja094@example.test','password':'ClaveSeguraCaja0942026!','role':'cashier'},tok)
        assert employee.status_code==200,employee.text
        cajero=call('/login','POST',{'email':'caja094@example.test','password':'ClaveSeguraCaja0942026!'}).json()['token']
        assert call(endpoint+'/by-client-key/'+client_key,token=cajero).status_code==403
        assert call('/platform/backups/status',token=tok).status_code==403
        with server.connection() as con:
            adminid=server.tid()
            con.execute('INSERT INTO users(id,email,display_name,password_hash,is_platform_admin) VALUES(?,?,?,?,1)',(adminid,'adm094@example.test','Admin',server.new_hash('ClaveEspecialDelAdmin0942026!')))
        admin=call('/login','POST',{'email':'adm094@example.test','password':'ClaveEspecialDelAdmin0942026!'}).json()['token']
        r=call('/platform/backups/run','POST',{},admin)
        assert r.status_code==200,r.text
        assert r.json()['valid'] is True
        archive=server.BACKUPS/r.json()['file']
        check=inspect_archive(archive)
        assert check['valid'] and check['files']>=2
        status=call('/platform/backups/status',token=admin)
        assert status.status_code==200 and status.json()['status']=='verificado'
        # Una copia corrupta no debe considerarse válida.
        damaged=root/'corrupted.zip'
        damaged.write_bytes(archive.read_bytes()[:-40])
        try:
            inspect_archive(damaged)
            raise AssertionError('El archivo truncado no se rechazó')
        except (ValueError,zipfile.BadZipFile):
            pass
        # Las copias son completas, con imágenes y misma clave de seguimiento.
        media=server.MEDIA/bid
        media.mkdir(parents=True,exist_ok=True)
        (media/'test.webp').write_bytes(b'imagen de prueba')
        mirror=root/'mirror'
        first=create_backup(server.DB,server.TRACK_KEY_FILE,server.MEDIA,server.BACKUPS,retention=2,mirror_dir=mirror)
        assert first['mirror']=='verificado'
        assert (mirror/first['file']).is_file()
        with zipfile.ZipFile(server.BACKUPS/first['file']) as z:
            assert 'uploads/'+bid+'/test.webp' in z.namelist()
        create_backup(server.DB,server.TRACK_KEY_FILE,server.MEDIA,server.BACKUPS,retention=2)
        assert len(list(server.BACKUPS.glob('mesa_lista_*.zip'))) <= 2
        print('OK: pedidos sin duplicados, consulta por clave, permisos, respaldos verificados, espejo y retención')
