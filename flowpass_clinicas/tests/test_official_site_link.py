"""Ensure the public KiosTap landing surface links, but never imports clinic data."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
OFFICIAL="https://flowpass-clinicas.onrender.com/"

class OfficialClinicasLinkTests(unittest.TestCase):
    def test_main_login_modules_and_staff_menu_link_to_separate_service(self):
        script=(ROOT/"servidor/web/premium_online.js").read_text(encoding="utf-8")
        self.assertEqual(script.count(OFFICIAL),3)
        self.assertIn("FlowPass Clínicas · Piloto",script)
        self.assertIn("APP INDEPENDIENTE · PILOTO",script)
        self.assertIn("rel=\\"noopener noreferrer\\"",script)
        self.assertNotIn("flowpass_clinicas.app",script)
        self.assertNotIn("diagnóstico automático",script)

    def test_install_page_and_asset_freshness(self):
        install=(ROOT/"servidor/web/instalar.html").read_text(encoding="utf-8")
        entry=(ROOT/"servidor/web/premium_online.html").read_text(encoding="utf-8")
        self.assertIn(OFFICIAL, install)
        self.assertIn("datos ficticios", install)
        self.assertIn("/premium_online.js?v=20261106-clinicas", entry)

    def test_clinic_data_remains_separated(self):
        from flowpass_clinicas.app import app, DB_PATH
        self.assertFalse(str(DB_PATH).endswith("mesa_lista.sqlite3"))
        self.assertTrue(any(r.path=="/api/bookings" for r in app.routes))

if __name__=="__main__":
    unittest.main()
