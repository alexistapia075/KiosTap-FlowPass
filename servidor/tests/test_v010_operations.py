"""Operación segura: no confundir almacenamiento temporal con persistencia."""
import os, sys, sqlite3, tempfile
from pathlib import Path
from unittest.mock import patch
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operations import verify_production_config, operating_mode
from remote_backups import upload_verified
from backup_manager import create_backup, inspect_archive
from scripts.restore_backup import restore


def test_pilot_without_secrets(monkeypatch,tmp_path):
    monkeypatch.delenv('MESA_PRODUCTION',raising=False)
    verify_production_config(tmp_path)
    assert operating_mode()=='pilot'


def test_production_rejects_ephemeral_and_missing_backup(monkeypatch,tmp_path):
    monkeypatch.setenv('MESA_PRODUCTION','1')
    monkeypatch.setenv('MESA_DATA_DIR','/tmp/mesa-missing')
    monkeypatch.setenv('MESA_PERSISTENT_VOLUME','1')
    monkeypatch.setenv('MESA_BACKUP_S3_BUCKET','test-bucket')
    monkeypatch.setenv('MESA_ENABLE_DAILY_BACKUPS','1')
    monkeypatch.setenv('MESA_ENABLE_PUBLIC_REGISTRATION','0')
    with pytest.raises(RuntimeError, match='/tmp'):
        verify_production_config(Path('/tmp/mesa-missing'))
    monkeypatch.delenv('MESA_BACKUP_S3_BUCKET')
    monkeypatch.setenv('MESA_DATA_DIR',str(tmp_path))
    with pytest.raises(RuntimeError,match='MESA_BACKUP_S3_BUCKET'):
        verify_production_config(tmp_path)
    monkeypatch.setenv('MESA_BACKUP_S3_BUCKET','test-bucket')
    # pytest crea tmp_path bajo /tmp; un disco de producción nunca debería estar ahí.
    with tempfile.TemporaryDirectory(prefix='mesa-prodtest-', dir=Path(__file__).resolve().parents[1]) as path:
        monkeypatch.setenv('MESA_DATA_DIR',path)
        monkeypatch.setattr('operations.os.path.ismount',lambda p:True)
        verify_production_config(Path(path))


def test_restore_preview_then_apply(monkeypatch,tmp_path):
    monkeypatch.delenv('MESA_PRODUCTION',raising=False)
    monkeypatch.delenv('MESA_BACKUP_S3_BUCKET',raising=False)
    original=tmp_path/'original';original.mkdir()
    db=original/'mesa_lista.sqlite3'
    with sqlite3.connect(db) as con:
        con.execute('CREATE TABLE orders(id INTEGER PRIMARY KEY, code TEXT)')
        con.execute("INSERT INTO orders(code) VALUES('pedido-listo')")
    (original/'tracking_secret.bin').write_bytes(b'clave-de-prueba')
    image=original/'uploads'/'demo';image.mkdir(parents=True)
    (image/'photo.webp').write_bytes(b'foto')
    archives=tmp_path/'archives'
    res=create_backup(db,original/'tracking_secret.bin',original/'uploads',archives)
    backup=archives/res['file']
    destination=tmp_path/'destination'
    preview=restore(backup,destination,apply=False,confirm_stopped=False)
    assert preview['valid'] is True and not destination.exists()
    with pytest.raises(RuntimeError,match='Apaga el servidor'):
        restore(backup,destination,apply=True,confirm_stopped=False)
    dest=restore(backup,destination,apply=True,confirm_stopped=True)
    assert dest['action']=='restored'
    with sqlite3.connect(destination/'mesa_lista.sqlite3') as con:
        assert con.execute('SELECT code FROM orders').fetchone()[0]=='pedido-listo'
    assert (destination/'uploads'/'demo'/'photo.webp').read_bytes()==b'foto'
    assert (destination/'tracking_secret.bin').read_bytes()==b'clave-de-prueba'


def test_s3_upload_checks_metadata(monkeypatch,tmp_path):
    fake=tmp_path/'backup.zip';fake.write_bytes(b'test archive')
    import hashlib
    sha=hashlib.sha256(fake.read_bytes()).hexdigest()
    monkeypatch.setenv('MESA_BACKUP_S3_BUCKET','example-bucket')
    store={}
    class FakeS3:
        def upload_file(self,path,bucket,key,ExtraArgs):
            store['bucket']=bucket;store['key']=key;store['extra']=ExtraArgs
        def head_object(self,Bucket,Key):
            return {'Metadata':{'sha256':store['extra']['Metadata']['sha256']},'ContentLength':fake.stat().st_size}
        def get_object(self,Bucket,Key):
            import io
            return {'Body':io.BytesIO(fake.read_bytes())}
    class FakeBoto:
        @staticmethod
        def client(*a,**k):return FakeS3()
    monkeypatch.setitem(sys.modules,'boto3',FakeBoto)
    result=upload_verified(fake,sha)
    assert result['status']=='verificado'
    assert store['bucket']=='example-bucket'


def test_server_refuses_production_when_initial_backup_not_verified(tmp_path):
    """El modo comercial no debe aceptar pedidos si la primera copia S3 falla."""
    import subprocess
    script='''
from unittest.mock import patch
import os
import server
# New independent legal/HTTPS launch gate is satisfied so this test isolates the backup gate.
os.environ.update(MESA_PUBLIC_URL='https://example.test', MESA_PRIVACY_CONTROLLER_NAME='Test Organization', MESA_PRIVACY_CONTACT_EMAIL='privacy@example.test', MESA_LEGAL_REVIEW_CONFIRMED='1', MESA_MFA_MASTER_KEY='AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=')
with patch.object(server,'operating_mode',return_value='production'), patch.object(server,'verify_production_config'):
 with patch.object(server,'backup_once',return_value={'remote': {'status':'no verificado'}}):
  try:server.startup()
  except RuntimeError as e:assert 'respaldo externo' in str(e)
  else:raise AssertionError('Aceptó arrancar sin backup verificado')
print('BACKUP_GATE_OK')
'''
    env={**os.environ,'MESA_DATA_DIR':str(tmp_path),'MESA_PRODUCTION':'0','MESA_ENABLE_DAILY_BACKUPS':'0'}
    result=subprocess.run([sys.executable,'-c',script],cwd=str(ROOT),env=env,text=True,capture_output=True,timeout=15)
    assert result.returncode==0,result.stdout+'\n'+result.stderr
    assert 'BACKUP_GATE_OK' in result.stdout
