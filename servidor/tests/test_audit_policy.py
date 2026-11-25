"""Regression tests for the new commercial policy, with synthetic SQLite data only.
Run from servidor: python -m unittest discover -s tests -p test_audit_policy.py -v
"""
import sqlite3
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from fastapi import FastAPI, HTTPException
from commercial_plans import attach_commercial_plans, Issue, Redeem
from feature_access import license_phase, attach_feature_access
from plan_catalog_admin import attach_plan_management, get_catalog

class CommercialPolicyTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE businesses(id TEXT PRIMARY KEY,active INTEGER,subscription TEXT);
        CREATE TABLE users(id TEXT PRIMARY KEY,display_name TEXT);
        CREATE TABLE memberships(business_id TEXT,user_id TEXT,role TEXT,active INTEGER,PRIMARY KEY(business_id,user_id));
        INSERT INTO businesses VALUES('b',1,'active');
        INSERT INTO businesses VALUES('other',1,'active');
        """)
        @contextmanager
        def connection():
            try:
                yield self.db
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
        self.connection=connection
        self.now=lambda:datetime.now(timezone.utc).isoformat()
        self.app=FastAPI()
        self.req=SimpleNamespace(url=SimpleNamespace(path=''),method='GET')
        self.auth=lambda req,bid,roles=None:({'id':'owner','is_platform_admin':False},{'role':'owner'})
        self.platform=lambda req:{'id':'admin'}
        self.audit=lambda *args:None
        self.attach()
        attach_feature_access(self.app,connection,self.auth,self.platform,self.audit,self.now)
        attach_plan_management(self.app,connection,self.platform)
    def attach(self):
        self.functions=attach_commercial_plans(self.app,self.connection,self.auth,self.platform,self.audit,self.now)
    def tearDown(self):
        self.db.close()
    def endpoint(self,path,method):
        return next(r.endpoint for r in self.app.routes if getattr(r,'path',None)==path and method in getattr(r,'methods',set()))
    def issue(self,plan,extra=0,days=30,bid='b'):
        return self.endpoint('/api/platform/businesses/{bid}/plan-codes','POST')(bid,Issue(plan=plan,days=days,extra_employees=extra,reference='TEST-ONLY'),self.req)
    def redeem(self,code,bid='b'):
        return self.endpoint('/api/businesses/{bid}/activate-plan','POST')(bid,Redeem(code=code),self.req)
    def member(self,uid):
        self.db.execute('INSERT INTO users VALUES(?,?)',(uid,uid))
        self.db.execute("INSERT INTO memberships VALUES('b',?,'cashier',1)",(uid,))
        self.db.commit()
    def test_grace_and_readonly_boundaries(self):
        e=datetime(2026,11,25,tzinfo=timezone.utc)
        for t,phase in ((-1,'active'),(0,'grace'),(3,'readonly'),(89,'readonly'),(90,'expired')):
            self.assertEqual(license_phase('active',e.isoformat(),at=e+timedelta(days=t)),phase)
        self.assertEqual(license_phase('revoked',e.isoformat(),at=e),'revoked')
        self.assertEqual(license_phase('active',e.isoformat(),False,at=e),'suspended')
        self.assertEqual(license_phase('active',None,at=e),'inactive')
    def test_all_plans_extra_monthly_and_annual(self):
        catalog=get_catalog(self.connection)
        for plan,p in catalog.items():
            self.assertEqual(p['extra_price_mxn'],49)
            self.assertEqual(self.issue(plan,2)['period_total_mxn'],p['price_mxn']+98)
            self.assertEqual(self.issue(plan,2,365)['period_total_mxn'],p['annual_price_mxn']+12*98)
    def test_essential_kiosk_extra_is_real_seat(self):
        r=self.redeem(self.issue('kiostap_esencial',2)['code'])
        self.assertEqual(r['kiosk_employee_limit'],4)
        self.assertEqual(r['policy_version'],1)
    def test_business_counts_unique_identity_and_allows_second_module(self):
        r=self.redeem(self.issue('combo_pro_negocio')['code'])
        self.assertEqual(r['shared_employee_limit'],10)
        verify_fp,assign_fp,verify_kt,assign_kt=self.functions[3],self.functions[4],self.functions[6],self.functions[7]
        for i in range(10):
            uid='u'+str(i);self.member(uid)
            with self.connection() as c:
                verify_kt(c,'b',uid);assign_kt(c,'b',uid)
        with self.connection() as c:
            verify_fp(c,'b','cashier','u0');assign_fp(c,'b','u0')
            with self.assertRaises(HTTPException) as caught:verify_fp(c,'b','cashier','new')
            self.assertEqual(caught.exception.status_code,409)
        self.assertEqual(self.functions[0]('b')['shared_active_employees'],10)
    def test_legacy_snapshot_survives_restart(self):
        # Simulate a code issued before this policy migration.
        code=self.issue('combo_pro_negocio')['code']
        self.db.execute('UPDATE commercial_codes SET policy_version=0,included_snapshot=3,kiosk_staff_snapshot=6,extra_price_snapshot=50')
        self.db.commit()
        r=self.redeem(code)
        self.assertEqual(r['employee_limit'],3)
        self.assertEqual(r['kiosk_employee_limit'],6)
        self.assertIsNone(r['shared_employee_limit'])
        self.app=FastAPI();self.attach()
        self.assertEqual(self.functions[0]('b')['kiosk_employee_limit'],6)
    def test_code_single_use_and_company_bound(self):
        code=self.issue('kiostap_esencial')['code']
        with self.assertRaises(HTTPException):self.redeem(code,'other')
        self.redeem(code)
        with self.assertRaises(HTTPException):self.redeem(code)
    def test_trial_is_free_single_and_not_extended_by_grace(self):
        route=self.endpoint('/api/platform/businesses/{bid}/plan-codes','POST')
        trial=route('b',Issue(plan='combo_pro_negocio',days=15,trial=True),self.req)
        self.assertTrue(trial['is_trial'])
        self.assertEqual(trial['period_total_mxn'],0)
        with self.assertRaises(HTTPException):route('b',Issue(plan='kiostap_esencial',days=15,trial=True),self.req)
        license=self.redeem(trial['code'])
        self.assertTrue(license['is_trial'])
        self.assertEqual(license['total_mxn'],0)
        self.assertEqual(license['period_days'],15)
        e=datetime(2026,11,25,tzinfo=timezone.utc)
        self.assertEqual(license_phase('active',e.isoformat(),at=e,trial=True),'readonly')
        paid=self.redeem(self.issue('combo_pro_negocio')['code'])
        self.assertFalse(paid['is_trial'])
        self.assertEqual(paid['period_total_mxn'],649)
        self.assertLess(datetime.fromisoformat(paid['paid_until'])-datetime.now(timezone.utc),timedelta(days=31))
    def test_trial_cannot_replace_paid_license(self):
        trial=self.endpoint('/api/platform/businesses/{bid}/plan-codes','POST')('b',Issue(plan='flowpass_solo',days=15,trial=True),self.req)
        self.redeem(self.issue('kiostap_esencial')['code'])
        with self.assertRaises(HTTPException):self.redeem(trial['code'])
    def test_public_catalog_no_quarterly(self):
        r=self.endpoint('/api/plans/catalog','GET')()
        self.assertEqual(r['period'],'30 o 365 días')

if __name__=='__main__':
    unittest.main()
