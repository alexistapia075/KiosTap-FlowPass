"""MFA regression checks isolated from user database / real credentials."""
import os, sys, subprocess, textwrap, base64
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from admin_mfa import new_secret,seal,unseal,code_for_step,otpauth_uri,encryption_key
from security_controls import verify_public_launch_prerequisites
import pytest

def test_totp_crypto_and_uri():
    s=new_secret()
    assert len(s)==32 and s.isascii()
    k=os.urandom(32)
    encrypted=seal(s,k,'u-1')
    assert s not in encrypted
    assert unseal(encrypted,k,'u-1')==s
    with pytest.raises(Exception):unseal(encrypted,k,'u-2')
    assert code_for_step('GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ',59//30)=='287082'  # RFC 6238 SHA1 at t=59
    assert 'otpauth://totp/' in otpauth_uri(s,'admin@example.test')

def test_launch_refuses_missing_mfa_encryption_key():
    env={'MESA_PUBLIC_URL':'https://app.example.test','MESA_PRIVACY_CONTROLLER_NAME':'Business',
         'MESA_PRIVACY_CONTACT_EMAIL':'privacidad@example.test','MESA_LEGAL_REVIEW_CONFIRMED':'1'}
    with pytest.raises(RuntimeError,match='MESA_MFA_MASTER_KEY'):verify_public_launch_prerequisites(env)
    env['MESA_MFA_MASTER_KEY']=base64.urlsafe_b64encode(os.urandom(32)).decode()
    verify_public_launch_prerequisites(env)

def test_platform_totp_enforced_and_old_session_revoked(tmp_path):
    script=r'''
import time, secrets
from fastapi.testclient import TestClient
import server
from admin_mfa import new_secret,seal,code_for_step,encryption_key
from pathlib import Path
user_id=server.tid()
with server.connection() as db:
 db.execute('INSERT INTO users(id,email,display_name,password_hash,active,is_platform_admin) VALUES(?,?,?,?,1,1)',
            (user_id,'platform@test.invalid','Administrator',server.new_hash('TestPassword!123456')))
client=TestClient(server.app)
creds={'email':'platform@test.invalid','password':'TestPassword!123456'}
first=client.post('/api/login',json=creds);assert first.status_code==200,first.text
old=first.json()['token']
secret=new_secret();key=encryption_key(server.TRACK_KEY)
with server.connection() as db:
 db.execute('INSERT INTO platform_mfa VALUES(?,?,?,?)',(user_id,seal(secret,key,user_id),-1,server.now()))
 db.execute('DELETE FROM sessions WHERE user_id=?',(user_id,))
assert client.get('/api/me',headers={'Authorization':'Bearer '+old}).status_code==401
assert client.post('/api/login',json=creds).status_code==401
assert client.post('/api/login',json={**creds,'otp':'000000'}).status_code==401
valid=code_for_step(secret,int(time.time()//30))
second=client.post('/api/login',json={**creds,'otp':valid});assert second.status_code==200,second.text
new=second.json()['token']
assert client.get('/api/me',headers={'Authorization':'Bearer '+new}).status_code==200
assert client.get('/api/platform/businesses',headers={'Authorization':'Bearer '+new}).status_code==200
assert client.post('/api/login',json={**creds,'otp':valid}).status_code==401  # prevent replay
# Admin with a session not verified via MFA must not enter.
with server.connection() as db:
 token=secrets.token_urlsafe(36)
 db.execute('INSERT INTO sessions(token_hash,user_id,expires_at,mfa_verified) VALUES (?,?,?,0)',
           (server.digest(token),user_id,int(time.time())+4000))
assert client.get('/api/me',headers={'Authorization':'Bearer '+token}).status_code==401
# Nonadmin authentication remains unchanged.
with server.connection() as db:
 db.execute('INSERT INTO users(id,email,display_name,password_hash,active,is_platform_admin) VALUES(?,?,?,?,1,0)',
            (server.tid(),'owner@test.invalid','Owner',server.new_hash('OwnerPassword!1234')))
assert client.post('/api/login',json={'email':'owner@test.invalid','password':'OwnerPassword!1234'}).status_code==200
print('MFA_V043_OK')
'''
    env={**os.environ,'MESA_DATA_DIR':str(tmp_path/'mfa-test'), 'MESA_PRODUCTION':'0',
         'MESA_ENABLE_DAILY_BACKUPS':'0','MESA_ENABLE_PUBLIC_REGISTRATION':'1'}
    r=subprocess.run([sys.executable,'-c',script],cwd=ROOT,env=env,capture_output=True,text=True,timeout=40)
    assert r.returncode==0,r.stdout+'\n'+r.stderr
    assert 'MFA_V043_OK' in r.stdout


def test_public_plan_descriptions_are_html_escaped():
    # Admin-edited catalog descriptions are server data, not trusted HTML.
    page=(ROOT/'web'/'planes.html').read_text()
    assert '<h3>${esc(p.name)}</h3>' in page
    assert '<li>${esc(x)}</li>' in page
    assert "'Consultar '+esc(p.name)" in page
