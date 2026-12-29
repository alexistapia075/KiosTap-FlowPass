"""Regresión de permisos por empleado con base de datos temporal y sin datos reales."""
import os
import tempfile
import time
import unittest
from types import SimpleNamespace

TEMP=tempfile.TemporaryDirectory(prefix="kiostap-permissions-")
os.environ['MESA_DATA_DIR']=TEMP.name
os.environ['MESA_PRODUCTION']='0'
os.environ['MESA_LEGACY_BEARER_AUTH']='1'
import server
from fastapi import HTTPException

class Req:
    def __init__(self, token, business, section="products", method="GET"):
        self.url=SimpleNamespace(path=f"/api/businesses/{business}/{section}")
        self.headers={"Authorization":"Bearer "+token}
        self.cookies={}
        self.method=method

class EmployeePermissionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a="business-a-permtest";cls.b="business-b-permtest"
        cls.owner="owner-permtest";cls.staff="staff-permtest";cls.staff2="staff2-permtest"
        cls.owner_token="owner-"+("o"*42)
        cls.staff_token="staff-"+("s"*42)
        with server.connection() as c:
            for bid in (cls.a,cls.b):
                c.execute("INSERT INTO businesses(id,slug,name,created_at) VALUES(?,?,?,?)",(bid,bid,bid,server.now()))
            for uid,role,bid,token in ((cls.owner,"owner",cls.a,cls.owner_token),(cls.staff,"cashier",cls.a,cls.staff_token)):
                c.execute("INSERT INTO users(id,email,display_name,password_hash) VALUES(?,?,?,?)",(uid,uid+"@example.invalid",uid,"test"))
                c.execute("INSERT INTO memberships(business_id,user_id,role,active) VALUES(?,?,?,1)",(bid,uid,role))
                c.execute("INSERT INTO sessions(token_hash,user_id,expires_at,mfa_verified) VALUES(?,?,?,0)",(server.digest(token),uid,int(time.time())+3600))
    def setUp(self):
        # Each test starts from an uncustomized legacy account.
        with server.connection() as c:
            c.execute("DELETE FROM kiosk_staff_permissions WHERE business_id=? AND user_id=?",(self.a,self.staff))

    def test_overview_role_exceptions_and_notes(self):
        owner=Req(self.owner_token,self.a,'overview')
        worker=Req(self.staff_token,self.a,'overview')
        cfg=server.RoleLayout(modules=['overview','home_notes','cashier'],dock=['overview','cashier'])
        with self.assertRaises(HTTPException):
            server.set_role_layout(worker,self.a,'cashier',cfg)
        server.set_role_layout(owner,self.a,'cashier',cfg)
        try:
            self.assertEqual(server.business_modules(self.a,worker)['dock'],cfg.dock)
            self.assertNotIn('sales',server.overview(worker,self.a))
            server.add_home_note(owner,self.a,server.HomeNote(body='privada'))
            server.add_home_note(owner,self.a,server.HomeNote(body='café',shared=True))
            notes=server.overview(worker,self.a)['notes']
            self.assertEqual([n['body'] for n in notes],['café'])
            with self.assertRaises(HTTPException):
                server.update_home_note(worker,self.a,notes[0]['id'],'remove')
            server.update_home_note(worker,self.a,notes[0]['id'],'done')
            server.update_staff_modules(owner,self.a,self.staff,server.StaffModulesUpdate(modules=['overview','home_sales']))
            view=server.overview(worker,self.a)
            self.assertEqual(len(view['sales']),7)
            self.assertNotIn('expenses',view)
            self.assertNotIn('notes',view)
            server.update_staff_modules(owner,self.a,self.staff,server.StaffModulesUpdate(inherit=True))
            self.assertNotIn('sales',server.overview(worker,self.a))
            self.assertEqual(len(server.overview(owner,self.a,365)['expenses']),365)
        finally:
            with server.connection() as c:
                c.execute('DELETE FROM kt_role_layout WHERE business_id=?',(self.a,))
                c.execute('DELETE FROM kt_home_notes WHERE business_id=?',(self.a,))

    def test_old_roles_keep_default_menu(self):
        with server.connection() as c:
            defaults=server.employee_sections(c,self.a,self.staff,"cashier")
            self.assertEqual(defaults,['catalog','cashier','history'])
        nav=server.business_modules(self.a,Req(self.staff_token,self.a,"modules"))['navigation']
        self.assertEqual(nav,defaults)

    def test_visibility_and_read_access_enforced(self):
        with server.connection() as c:
            server.save_employee_sections(c,self.a,self.staff,['dashboard','catalog'])
        member=server.require_business(Req(self.staff_token,self.a,"orders"),self.a)
        self.assertEqual(member[1]['role'],'cashier')
        server.require_business(Req(self.staff_token,self.a,"products"),self.a)
        with self.assertRaises(HTTPException) as error:
            server.require_business(Req(self.staff_token,self.a,"shift"),self.a,('cashier',))
        self.assertEqual(error.exception.status_code,403)
        with self.assertRaises(HTTPException):
            server.require_business(Req(self.staff_token,self.b,"orders"),self.b)
        self.assertTrue(server.websocket_authorized(self.staff_token,self.a))
        with server.connection() as c:
            server.save_employee_sections(c,self.a,self.staff,['catalog'])
        with self.assertRaises(HTTPException):
            server.require_business(Req(self.staff_token,self.a,"orders"),self.a)
        self.assertFalse(server.websocket_authorized(self.staff_token,self.a))

    def test_owner_can_update_but_staff_cannot(self):
        data=server.StaffModulesUpdate(modules=['kitchen','history'])
        response=server.update_staff_modules(Req(self.owner_token,self.a,f"staff/{self.staff}/modules","PUT"),self.a,self.staff,data)
        self.assertEqual(response['modules'],['kitchen','history'])
        with self.assertRaises(HTTPException) as error:
            server.update_staff_modules(Req(self.staff_token,self.a,f"staff/{self.staff}/modules","PUT"),self.a,self.staff,data)
        self.assertEqual(error.exception.status_code,403)
        with self.assertRaises(HTTPException):
            server.update_staff_modules(Req(self.owner_token,self.a,f"staff/{self.owner}/modules","PUT"),self.a,self.owner,data)
        with self.assertRaises(HTTPException):
            server.update_staff_modules(Req(self.owner_token,self.b,f"staff/{self.staff}/modules","PUT"),self.b,self.staff,data)

    def test_modules_never_escalate_role_and_bad_modules_rejected(self):
        with server.connection() as c:
            server.save_employee_sections(c,self.a,self.staff,['cashier','kitchen','products'])
        with self.assertRaises(HTTPException):
            server.require_business(Req(self.staff_token,self.a,"audit"),self.a,('owner',))
        with server.connection() as c:
            with self.assertRaises(HTTPException) as error:
                server.save_employee_sections(c,self.a,self.staff,['staff'])
        self.assertEqual(error.exception.status_code,422)

    def test_message_grant_and_revoke(self):
        owner=Req(self.owner_token,self.a,"messages")
        server.require_business(owner,self.a)
        for sections in ([],['messages'],[]):
            server.update_staff_modules(Req(self.owner_token,self.a,"staff","PUT"),self.a,self.staff,
                                        server.StaffModulesUpdate(modules=sections))
            for resource,method in [('messages','GET'),('messages/unread-count','GET'),('messages','POST')]:
                req=Req(self.staff_token,self.a,resource,method)
                if sections:
                    server.require_business(req,self.a)
                else:
                    with self.assertRaises(HTTPException) as denial:
                        server.require_business(req,self.a)
                    self.assertEqual(denial.exception.status_code,403)
                with self.assertRaises(HTTPException):
                    server.require_business(Req(self.staff_token,self.b,resource,method),self.b)

    def test_persistent_window(self):
        args=('192.0.2.11','/api/login',2,60)
        self.assertTrue(server.admit_auth_request(*args,1000))
        self.assertTrue(server.admit_auth_request(*args,1001))
        server._RATE.clear()
        self.assertFalse(server.admit_auth_request(*args,1002))
        self.assertTrue(server.admit_auth_request(*args,1060))

    def test_owner_navigation_never_disappears(self):
        result=server.business_modules(self.a,Req(self.owner_token,self.a,"modules"))
        self.assertIn('staff',result['navigation'])
        self.assertIn('audit',result['navigation'])

if __name__=="__main__":
    unittest.main()
