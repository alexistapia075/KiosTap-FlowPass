"""Run from servidor with python -m unittest discover -s tests -p test_connect.py."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
import unittest
from types import SimpleNamespace
from fastapi import HTTPException
import kt_connect as kt
import commercial_plans as plans

class Routes:
    def register(self, path, **_):
        def attach(fn):
            setattr(self, fn.__name__, fn)
            return fn
        return attach
    get = post = put = delete = register

def login(req):
    return req.actor

def admin(req):
    if not req.actor.get('is_platform_admin'):
        raise HTTPException(403, 'admin')
    return req.actor

def now():
    return datetime.now(timezone.utc).isoformat()

class ConnectTest(unittest.TestCase):
    def setUp(self):
        db=self.db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript("""
         PRAGMA foreign_keys=ON;
         CREATE TABLE users(id TEXT PRIMARY KEY,email TEXT UNIQUE,display_name,password_hash,
            active DEFAULT 1,is_platform_admin DEFAULT 0);
         CREATE TABLE sessions(user_id);
         CREATE TABLE businesses(id TEXT PRIMARY KEY,name,slug UNIQUE,active DEFAULT 1,subscription DEFAULT 'trial',created_at);
         CREATE TABLE memberships(business_id,user_id,role,active);
         CREATE TABLE platform_messages(id,business_id,sender_role,sender_user_id,body,created_at);
         CREATE TABLE feature_entitlements(business_id,feature,status,paid_until,source,updated_by,updated_at,
            UNIQUE(business_id,feature));
         INSERT INTO users(id,display_name,is_platform_admin) VALUES('root','Admin',1),('other','Cliente',0);
         INSERT INTO businesses(id,name,slug) VALUES('a','A','uno'),('b','B','dos');
        """)
        @contextmanager
        def conn():
            with db:
                yield db
        self.root=SimpleNamespace(actor=dict(id='root',display_name='Admin',is_platform_admin=1))
        self.other=SimpleNamespace(actor=dict(id='other',display_name='Cliente'))
        self.public=SimpleNamespace(headers={'X-KT-Connect':'1'})
        r=self.r=Routes()
        audit=lambda *args:None
        kt.attach_connect(r,conn,login,admin,audit,now,None,lambda password:'stored',
                          lambda raw:hashlib.sha256(raw.encode()).hexdigest())
        plans.attach_commercial_plans(r,conn,None,admin,audit,now,connect_login=login)
        self.grants=kt.Grants(create=True,message=True,businesses=['a'])
        self.worker=kt.Worker(name='Agente',email='agent@example.com',grants=self.grants)
        key=r.worker(self.worker,self.root)['invitation']
        self.enroll=kt.Enrollment(invitation=key,password='unittest-only-pass')
        r.enroll(self.enroll,self.public)
        uid=db.execute('SELECT uid FROM connect_team').fetchone()[0]
        self.staff=SimpleNamespace(actor=dict(id=uid,display_name='Agente'))
        self.uid=uid

    def blocked(self,status,fn,*args):
        with self.assertRaises(HTTPException) as error:
            fn(*args)
        self.assertEqual(error.exception.status_code,status)

    def test_enrollment_and_isolation(self):
        r=self.r
        self.blocked(400,r.enroll,self.enroll,self.public)
        self.blocked(403,r.me,self.other)
        self.blocked(403,r.worker,self.worker,self.staff)
        self.assertEqual([x['id'] for x in r.me(self.staff)['businesses']],['a'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM memberships').fetchone()[0],0)
        msg=kt.Message(body='Bienvenido')
        r.send('a',msg,self.staff)
        self.assertEqual(r.thread('a',self.staff)[0]['body'],msg.body)
        self.blocked(403,r.thread,'b',self.staff)
        self.blocked(403,r.send,'b',msg,self.staff)
        r.grants(self.uid,kt.Grants(),self.root)
        self.blocked(403,r.thread,'a',self.staff)
        self.blocked(403,r.grants,self.uid,self.grants,self.staff)

    def invite(self):
        body=kt.Owner(name='Dueño',email='owner@example.com',slug='ejemplo',business_name='Ejemplo')
        return kt.Enrollment(invitation=self.r.owner(body,self.staff)['invitation'],password='owner-password-test')

    def test_new_owner(self):
        key=self.invite()
        self.assertFalse(self.r.enroll(key,self.public)['team'])
        self.assertEqual(self.db.execute("SELECT role FROM memberships").fetchone()[0],'owner')
        self.assertEqual(len(self.r.me(self.staff)['businesses']),2)
        self.blocked(400,self.r.enroll,key,self.public)

    def test_revocation(self):
        key=self.invite()
        self.db.execute('INSERT INTO sessions VALUES(?)',(self.uid,))
        self.db.commit()
        self.r.revoke(self.uid,self.root)
        self.assertEqual(self.db.execute('SELECT count(*) FROM sessions').fetchone()[0],0)
        self.blocked(403,self.r.me,self.staff)
        self.blocked(400,self.r.enroll,key,self.public)

    def test_expired_and_cancelled(self):
        key=self.invite()
        self.db.execute('UPDATE connect_invites SET expires=1')
        self.db.commit()
        self.blocked(400,self.r.enroll,key,self.public)
        key=self.invite()
        iid=self.r.me(self.root)['pending'][0]['id']
        self.r.cancel(iid,self.root)
        self.blocked(400,self.r.enroll,key,self.public)

    def test_license_scope_one_use_and_audit(self):
        code=plans.code_new()
        body=plans.Redeem(code=code)
        self.db.execute("""INSERT INTO commercial_codes(id,business_id,code_hash,plan,extra_employees,days,
           reference,issued_by,issued_at,kiosk_staff_snapshot) VALUES('test','a',?,'kiostap_esencial',0,30,
           'fixture','root',?,2)""",(plans.stamp(code),now()))
        self.db.commit()
        activate=self.r.assisted_activation
        self.blocked(403,activate,'a',body,self.staff)
        self.r.grants(self.uid,kt.Grants(activate=True,businesses=['a']),self.root)
        self.blocked(403,activate,'b',body,self.staff)
        self.assertIn('paid_until',activate('a',body,self.staff))
        self.blocked(400,activate,'a',body,self.staff)
        self.assertEqual(self.db.execute('SELECT redeemed_by FROM commercial_codes').fetchone()[0],self.uid)
        self.assertNotIn(code,json.dumps(self.r.me(self.root)))
        self.assertEqual(self.r.me(self.root)['events'][0]['kind'],'activate')
