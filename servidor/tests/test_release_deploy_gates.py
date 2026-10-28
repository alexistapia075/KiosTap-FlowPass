"""Config checks for the candidate deployment; no live cloud access implied."""
from pathlib import Path
import base64, pytest, yaml
from security_controls import verify_public_launch_prerequisites
from operations import verify_production_config


def test_blueprint_requires_persistent_disk_and_no_unsafe_public_registration():
    y=yaml.safe_load((Path(__file__).resolve().parents[2]/'render.yaml').read_text())
    assert len(y['services'])==1
    service=y['services'][0]
    assert service['disk']['mountPath']=='/var/data'
    assert service['autoDeployTrigger']=='off'
    assert service['startCommand'].count('--workers 1')==1
    env={x['key']:x for x in service['envVars']}
    assert env['MESA_PRODUCTION']['value']=='1'
    assert env['MESA_ENABLE_PUBLIC_REGISTRATION']['value']=='0'
    assert env['MESA_ALLOW_LEGACY_ORDERS']['value']=='0'
    assert env['MESA_BACKUP_S3_BUCKET']['sync'] is False
    assert env['AWS_SECRET_ACCESS_KEY']['sync'] is False
    assert env['MESA_LEGAL_REVIEW_CONFIRMED']['sync'] is False
    assert env['FORWARDED_ALLOW_IPS']['sync'] is False


def test_legal_https_and_mfa_prerequisites_reject_missing():
    with pytest.raises(RuntimeError,match='MESA_PUBLIC_URL'):
        verify_public_launch_prerequisites({})
    valid={'MESA_PUBLIC_URL':'https://example.invalid','MESA_PRIVACY_CONTROLLER_NAME':'Test Legal Controller',
           'MESA_PRIVACY_CONTACT_EMAIL':'privacidad@example.invalid',
           'MESA_MFA_MASTER_KEY':base64.urlsafe_b64encode(bytes(range(32))).decode(),
           'MESA_LEGAL_REVIEW_CONFIRMED':'1'}
    verify_public_launch_prerequisites(valid)
    valid['MESA_LEGAL_REVIEW_CONFIRMED']='0'
    with pytest.raises(RuntimeError,match='MESA_LEGAL_REVIEW_CONFIRMED'):
        verify_public_launch_prerequisites(valid)


def test_no_ephemeral_production(monkeypatch,tmp_path):
    monkeypatch.setenv('MESA_PRODUCTION','1')
    monkeypatch.setenv('MESA_DATA_DIR',str(tmp_path))
    monkeypatch.setenv('MESA_PERSISTENT_VOLUME','1')
    monkeypatch.setenv('MESA_BACKUP_S3_BUCKET','test-private-bucket')
    monkeypatch.setenv('MESA_ENABLE_DAILY_BACKUPS','1')
    monkeypatch.setenv('MESA_ENABLE_PUBLIC_REGISTRATION','0')
    with pytest.raises(RuntimeError,match='disco realmente montado'):
        verify_production_config(tmp_path)
