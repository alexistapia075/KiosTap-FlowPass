"""Focused privacy/security regression checks; no personal data or production accounts."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from security_controls import verify_public_launch_prerequisites, requires_private_response


def test_production_launch_requires_https_identity_and_review():
    with pytest.raises(RuntimeError, match='https'):
        verify_public_launch_prerequisites({})
    with pytest.raises(RuntimeError, match='MESA_PRIVACY_CONTACT_EMAIL'):
        verify_public_launch_prerequisites({'MESA_PUBLIC_URL':'https://demo.example', 'MESA_PRIVACY_CONTROLLER_NAME':'Company'})
    verify_public_launch_prerequisites({'MESA_PUBLIC_URL':'https://business.example',
        'MESA_PRIVACY_CONTROLLER_NAME':'Company', 'MESA_PRIVACY_CONTACT_EMAIL':'privacy@example.test',
        'MESA_LEGAL_REVIEW_CONFIRMED':'1',
        'MESA_MFA_MASTER_KEY':'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='})


def test_sensitive_paths_never_cached_by_policy():
    for path in ['/', '/cloud', '/api/me', '/api/login', '/platform/console', '/premium_online.js']:
        assert requires_private_response(path)


def test_security_headers_consent_and_public_notices(tmp_path):
    script = r'''
from fastapi.testclient import TestClient
import server
with TestClient(server.app) as c:
    loginpage=c.get('/')
    assert loginpage.status_code==200
    assert loginpage.headers.get('X-Frame-Options')=='DENY'
    assert 'frame-ancestors' in loginpage.headers.get('Content-Security-Policy','')
    assert loginpage.headers.get('Cache-Control')=='no-store, private'
    assert loginpage.headers.get('X-Content-Type-Options')=='nosniff'
    for path in ('/platform/licenses', '/platform/plans', '/platform'):
        embedded = c.get(path, params={'embed':'1'})
        assert embedded.status_code == 200
        assert embedded.headers['X-Frame-Options'] == 'SAMEORIGIN'
        assert "frame-ancestors 'self';" in embedded.headers['Content-Security-Policy']
        assert c.get(path).headers['X-Frame-Options'] == 'DENY'
    assert c.get('/platform/control?embed=1').headers['X-Frame-Options'] == 'DENY'
    assert c.get('/api/platform/plans?embed=1').status_code in (401, 403)
    assert c.get('/privacidad').status_code==200
    assert 'NO PUBLICAR' in c.get('/privacidad').text
    assert c.get('/terminos').status_code==200
    assert c.get('/api/legal/status').status_code==401
    body={'business_name':'Demostración','slug':'seguro-prueba-1','name':'Dueña','email':'duena@ejemplo.test','password':'Ejemplo_Prueba_Segura_2026!','template':'blank','accept_terms':True,'acknowledge_privacy':True}
    create=c.post('/api/register',json=body)
    assert create.status_code==201, create.text
    headers={'Authorization':'Bearer '+create.json()['token']}
    status=c.get('/api/legal/status',headers=headers).json()
    assert status['accepted'] is True
    assert status['recorded_at']
    with server.connection() as db:
        assert db.execute('SELECT COUNT(1) FROM legal_acceptances').fetchone()[0]==1
    bad=c.post('/api/legal/accept',headers=headers,json={'accept_terms':False,'acknowledge_privacy':True})
    assert bad.status_code==422
    good=c.post('/api/legal/accept',headers=headers,json={'accept_terms':True,'acknowledge_privacy':True})
    assert good.status_code==200
    assert c.get('/api/me',headers=headers).headers['Cache-Control']=='no-store, private'
    assert '/privacidad' in c.get('/flowpass/piloto-empresa').text or c.get('/flowpass/piloto-empresa').status_code==404
print('LEGAL_SECURITY_V042_OK')
'''
    env={**os.environ,'MESA_DATA_DIR':str(tmp_path/'secure'), 'MESA_PRODUCTION':'0',
          'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_ENABLE_PUBLIC_REGISTRATION':'1'}
    result=subprocess.run([sys.executable,'-c',script],cwd=ROOT,env=env,capture_output=True,text=True,timeout=45)
    assert result.returncode==0,result.stdout+'\n'+result.stderr
    assert 'LEGAL_SECURITY_V042_OK' in result.stdout
