"""Functional checks on temporary local accounts only."""
import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

tmp=tempfile.TemporaryDirectory()
os.environ['MESA_DATA_DIR']=tmp.name
os.environ['MESA_PRODUCTION']='0'
os.environ['MESA_LEGACY_BEARER_AUTH']='0'
import server
import admin_mfa
assert server.DB.parent.resolve()==Path(tmp.name).resolve()

prefix='/api/account/security'
def post(c,action,**data):
    return c.post(prefix+'/'+action,json=data,headers={'X-CSRF-Token':c.cookies['kt_csrf']})

class ShieldTest(unittest.TestCase):
    def setUp(self):
        self.c=TestClient(server.app)
        self.other=TestClient(server.app)
        name='shop'+secrets.token_hex(5)
        self.auth={'email':name+'@example.com','password':secrets.token_urlsafe(24)}
        r=self.c.post('/api/register',json=dict(**self.auth,business_name='Demo Local',slug=name,
                      name='Propietario',template='blank',accept_terms=True,acknowledge_privacy=True))
        self.assertEqual(r.status_code,201)
        self.assertTrue(self.c.get(prefix).json()['owner'])
        self.assertEqual(self.other.post('/api/login',json=self.auth).status_code,200)

    def test_review_and_end(self):
        evt=self.c.get(prefix+'/alerts').json()['latest']
        self.assertIsNotNone(evt)
        self.assertTrue(post(self.c,'review/'+str(evt['seq'])).is_success)
        self.assertIsNone(self.c.get(prefix+'/alerts').json()['latest'])
        data=self.c.get(prefix).json()['events']
        self.assertEqual(len(data),2)
        self.assertNotIn('sid',data[0])
        target=next(v['public_id'] for v in data if not v['current'])
        self.assertEqual(post(self.c,'revoke/'+target).status_code,200)
        self.assertEqual(self.other.get(prefix).status_code,401)
        self.assertEqual(self.c.get(prefix).status_code,200)

    def test_pair_and_recover(self):
        c=self.c
        setup=post(c,'setup',password=self.auth['password'])
        self.assertEqual(setup.status_code,200)
        self.assertIn('no-store',setup.headers['cache-control'])
        info=setup.json()
        self.assertEqual(len(set(info['backups'])),8)
        self.assertFalse(c.get(prefix).json()['enabled'])
        now=int(time.time()//admin_mfa.STEP)
        otp=admin_mfa.code_for_step(info['secret'],now)
        self.assertEqual(post(c,'confirm',code=otp,setup_id=info['setup_id']).status_code,200)
        self.assertEqual(self.other.get(prefix).status_code,401)
        self.assertEqual(self.other.post('/api/login',json=self.auth).status_code,401)
        self.assertEqual(self.other.post('/api/login',json=dict(**self.auth,otp=otp)).status_code,401)
        backup=dict(**self.auth,otp=info['backups'][0])
        self.assertEqual(self.other.post('/api/login',json=backup).status_code,200)
        self.assertEqual(self.other.get(prefix).json()['remaining'],7)
        self.assertEqual(TestClient(server.app).post('/api/login',json=backup).status_code,401)
        self.assertEqual(post(self.other,'disable',password=self.auth['password'],code=info['backups'][1]).status_code,200)
        self.assertFalse(self.other.get(prefix).json()['enabled'])
        self.assertEqual(c.get(prefix).status_code,401)
        self.assertEqual(c.post('/api/login',json=self.auth).status_code,200)
