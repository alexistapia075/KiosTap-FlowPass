"""FlowPass Clínicas isolated commercial administration regression suite.

No real medical data; each case uses an independent temporary SQLite database.
"""
import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

backend = importlib.import_module("flowpass_clinicas.app")


class ClinicasTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = backend.DB_PATH
        backend.DB_PATH = Path(self.temp.name) / "clinic.sqlite3"
        backend.initialize()
        self.admin_id = backend.bootstrap("admin-test", "Administración Ficticia", "LongFakePassword123")
        self.client = TestClient(backend.app)
        self.headers = {}
        response = self.client.post("/api/login", json={
            "username": "admin-test", "password": "LongFakePassword123"
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.headers = {"x-csrf-token": response.json()["csrf"]}

    def tearDown(self):
        self.client.close()
        backend.DB_PATH = self.old_path
        self.temp.cleanup()

    def post(self, endpoint, body=None, expected=200, headers=None):
        result = self.client.post(endpoint, json=body if body is not None else {},
                                  headers=self.headers if headers is None else headers)
        self.assertEqual(result.status_code, expected, result.text)
        return result.json()

    def staff(self, username="doctor-1", role="professional"):
        response = self.post("/api/staff", {
            "username": username, "name": "Profesional Ficticio",
            "role": role, "password": "PasswordFicticio123"
        }, expected=201)
        return response["id"]

    def service(self):
        return self.post("/api/services", {
            "name": "Atención administrativa", "minutes": 45, "price_cents": 35000
        }, expected=201)["id"]

    def booking(self, service_id, professional_id, when="10:00"):
        return self.post("/api/bookings", {
            "client_alias": "Cliente TEST-001",
            "service_id": service_id, "professional_id": professional_id,
            "day": "2026-12-04", "start_time": when,
        }, expected=201)["id"]

    def test_full_schedule_checkin_payment_report(self):
        pro = self.staff()
        service = self.service()
        booking = self.booking(service, pro)
        booked = self.client.get("/api/bookings?day=2026-12-04")
        self.assertEqual(booked.status_code, 200)
        self.assertEqual(len(booked.json()["bookings"]), 1)
        self.post(f"/api/bookings/{booking}/charge", {"method": "cash"}, expected=409)
        self.post(f"/api/bookings/{booking}/status", {"status": "checked_in"})
        self.post(f"/api/bookings/{booking}/status", {"status": "completed"})
        paid = self.post(f"/api/bookings/{booking}/charge", {"method": "card"}, expected=201)
        self.assertEqual(paid["amount_cents"], 35000)
        self.post(f"/api/bookings/{booking}/charge", {"method": "cash"}, expected=409)
        totals = self.client.get("/api/report?from_day=2026-12-04&to_day=2026-12-04")
        self.assertEqual(totals.json()["gross_cents"], 35000)
        self.assertEqual(totals.json()["payments"], 1)
        self.assertEqual(totals.json()["appointments"], 1)
        self.assertIn("no-store", totals.headers["cache-control"])
        self.assertIn("frame-ancestors", totals.headers["content-security-policy"])
        self.assertEqual(self.post(f"/api/bookings/{booking}/status",
                                   {"status": "cancelled"}, expected=409)["detail"],
                         "Cambio de estado no permitido")

    def test_overlap_conflict_and_adjacent_slot(self):
        pro = self.staff()
        service = self.service()
        self.booking(service, pro, "11:00")
        self.post("/api/bookings", {
            "client_alias": "Cliente TEST-002", "service_id": service,
            "professional_id": pro, "day": "2026-12-04", "start_time": "11:30"
        }, expected=409)
        self.booking(service, pro, "11:45")
        self.assertEqual(len(self.client.get("/api/bookings?day=2026-12-04").json()["bookings"]), 2)

    def test_permissions_and_csrf(self):
        pro = self.staff()
        service = self.service()
        booking = self.booking(service, pro)
        second = self.staff("doctor-2")
        self.post(f"/api/bookings/{booking}/status", {"status": "checked_in"}, expected=403, headers={})
        outsider = TestClient(backend.app)
        try:
            self.assertEqual(outsider.get("/api/bookings?day=2026-12-04").status_code, 401)
            logged = outsider.post("/api/login", json={
                "username": "doctor-2", "password": "PasswordFicticio123"
            })
            self.assertEqual(logged.status_code, 200)
            h = {"x-csrf-token": logged.json()["csrf"]}
            self.assertEqual(outsider.get("/api/report?from_day=2026-12-04&to_day=2026-12-04").status_code, 403)
            self.assertEqual(outsider.get("/api/bookings?day=2026-12-04").json()["bookings"], [])
            denied = outsider.post(f"/api/bookings/{booking}/status",
                                  json={"status": "completed"}, headers=h)
            self.assertEqual(denied.status_code, 403)
            self.assertEqual(outsider.post("/api/staff", json={
                "username": "hacker", "name": "Usuario de prueba", "role": "professional",
                "password": "SomePasswordLong"
            }, headers=h).status_code, 403)
        finally:
            outsider.close()
        self.assertTrue(second)

    def test_reception_cannot_change_configuration(self):
        receptionist = self.staff("reception-1", "reception")
        service = self.service()
        pro = self.staff()
        browser = TestClient(backend.app)
        try:
            logged = browser.post("/api/login", json={
                "username": "reception-1", "password": "PasswordFicticio123"
            })
            self.assertEqual(logged.status_code, 200)
            h = {"x-csrf-token": logged.json()["csrf"]}
            self.assertEqual(browser.post("/api/services", headers=h, json={
                "name": "No permitido", "minutes": 20, "price_cents": 300
            }).status_code, 403)
            self.assertEqual(browser.post("/api/bookings", headers=h, json={
                "client_alias": "Cliente TEST-003", "service_id": service,
                "professional_id": pro, "day": "2026-12-04", "start_time": "12:00"
            }).status_code, 201)
        finally:
            browser.close()
        self.assertTrue(receptionist)

    def test_disallow_clinical_fields_and_bootstrap_repeat(self):
        pro = self.staff()
        service = self.service()
        request = self.client.post("/api/bookings", headers=self.headers, json={
            "client_alias": "Cliente TEST-001",
            "service_id": service, "professional_id": pro,
            "day": "2026-12-04", "start_time": "13:00",
            "diagnosis": "NOT ALLOWED"
        })
        self.assertEqual(request.status_code, 422)
        with self.assertRaises(ValueError):
            backend.bootstrap("another", "Administrador", "AnotherPasswordLong")
        with backend.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM bookings").fetchone()[0], 0)
            with self.assertRaises(Exception):
                c.execute("UPDATE audit SET action='tampered'")

    def test_wrong_password_and_logout(self):
        client = TestClient(backend.app)
        try:
            self.assertEqual(client.post("/api/login", json={
                "username": "admin-test", "password": "Wrong"
            }).status_code, 401)
        finally:
            client.close()
        self.post("/api/logout")
        self.assertEqual(self.client.get("/api/session").status_code, 401)

    def test_public_demo_requires_synthetic_references(self):
        professional=self.staff()
        service=self.service()
        with patch.dict(os.environ, {"FLOWPASS_CLINICAS_DEMO":"1"}):
            self.post("/api/bookings", {
                "client_alias":"Paciente real NO ACEPTADO","service_id":service,
                "professional_id":professional,"day":"2026-12-04",
                "start_time":"10:00"
            },expected=422)
            self.post("/api/staff", {
                "username":"doctor-test","name":"Nombre real no permitido",
                "role":"professional","password":"PasswordFicticio123"
            },expected=422)
            accepted=self.post("/api/bookings",{
                "client_alias":"TEST-001","service_id":service,
                "professional_id":professional,"day":"2026-12-04",
                "start_time":"10:00"
            },expected=201)
            self.assertTrue(accepted["id"])
            self.assertTrue(self.client.get("/api/health").json()["demo"])
        self.assertFalse(self.client.get("/api/health").json()["demo"])

    def test_health_prototype_not_imported(self):
        import sys
        self.assertNotIn("flowpass_health_demo_api", sys.modules)
        self.assertNotIn("flowpass_health_record_lab", sys.modules)
        self.assertNotIn("flowpass_appointments", sys.modules)
        self.assertNotIn("flowpass_finance", sys.modules)


if __name__ == "__main__":
    unittest.main()
