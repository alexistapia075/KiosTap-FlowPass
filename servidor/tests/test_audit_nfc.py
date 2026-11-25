"""NFC request regression tests: synthetic data and direct endpoint calls."""
import sqlite3
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from fastapi import FastAPI, HTTPException
from nfc_requests import attach_nfc_requests, CardRequest, ChangeStatus

class NFCRequestsTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE businesses(id TEXT PRIMARY KEY,active INTEGER,name TEXT);
        CREATE TABLE commercial_licenses(business_id TEXT PRIMARY KEY,status TEXT,paid_until TEXT,is_trial INTEGER,plan TEXT);
        INSERT INTO businesses VALUES('a',1,'Test A'),('b',1,'Test B');
        """)
        self.until=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat()
        self.db.execute("INSERT INTO commercial_licenses VALUES('a','active',?,0,'kiostap_pro')",(self.until,))
        self.db.commit()
        @contextmanager
        def connection():
            try:
                yield self.db
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
        def require(req,bid,roles):
            if req.role!='owner' or req.bid!=bid:raise HTTPException(403)
            return {'id':'owner'},{'role':'owner'}
        def admin(req):
            if req.role!='admin':raise HTTPException(403)
            return {'id':'platform'}
        self.app=FastAPI()
        attach_nfc_requests(self.app,connection,require,admin,lambda *args:None,lambda:datetime.now(timezone.utc).isoformat())
        self.owner=SimpleNamespace(role='owner',bid='a')
        self.admin=SimpleNamespace(role='admin',bid=None)
    def endpoint(self,path,method):
        return next(r.endpoint for r in self.app.routes if getattr(r,'path',None)==path and method in getattr(r,'methods',set()))
    def make(self,**kwargs):
        data={'quantity':2,'purpose':'menu','request_key':'test-request-000001'}
        data.update(kwargs)
        return CardRequest(**data)
    def post(self,req=None,bid='a',**kwargs):
        return self.endpoint('/api/businesses/{bid}/nfc-requests','POST')(bid,self.make(**kwargs),req or self.owner)
    def test_discount_and_idempotency(self):
        a=self.post();b=self.post()
        self.assertEqual(a['total_mxn'],250)
        self.assertEqual(a['id'],b['id'])
        self.assertTrue(b['duplicate'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM nfc_requests').fetchone()[0],1)
        with self.assertRaises(HTTPException):self.post(quantity=3)
    def test_paid_active_only(self):
        for plan,trial,status,days in [('kiostap_pro',1,'active',2),('flowpass_solo',0,'active',2),('kiostap_pro',0,'revoked',2),('kiostap_pro',0,'active',-1)]:
            self.db.execute("UPDATE commercial_licenses SET plan=?,is_trial=?,status=?,paid_until=? WHERE business_id='a'",(plan,trial,status,(datetime.now(timezone.utc)+timedelta(days=days)).isoformat()))
            self.db.commit()
            with self.assertRaises(HTTPException):self.post()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM nfc_requests').fetchone()[0],0)
    def test_owner_and_admin_permissions(self):
        with self.assertRaises(HTTPException):self.post(SimpleNamespace(role='cashier',bid='a'))
        with self.assertRaises(HTTPException):self.post(bid='b')
        r=self.post()
        with self.assertRaises(HTTPException):self.endpoint('/api/platform/nfc-requests','GET')(self.owner)
        with self.assertRaises(HTTPException):self.endpoint('/api/businesses/{bid}/nfc-requests','GET')('a',SimpleNamespace(role='owner',bid='b'))
        update=self.endpoint('/api/platform/nfc-requests/{rid}/status','PUT')
        with self.assertRaises(HTTPException):update(r['id'],ChangeStatus(status='delivered'),self.admin)
        self.assertEqual(update(r['id'],ChangeStatus(status='confirmed'),self.admin)['status'],'confirmed')
        self.assertEqual(update(r['id'],ChangeStatus(status='delivered'),self.admin)['status'],'delivered')
    def tearDown(self):self.db.close()

if __name__=='__main__':unittest.main()
