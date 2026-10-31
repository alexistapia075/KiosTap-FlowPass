"""Comprobaciones de seguridad para el piloto CSS de Prismatic Motion."""
from pathlib import Path
import unittest

WEB = Path(__file__).resolve().parents[1] / "web"

class PrismaticMotionTests(unittest.TestCase):
    def test_animation_javascript_stays_disabled(self):
        source = (WEB / "prismatic_motion_v1.js").read_text(encoding="utf-8")
        self.assertNotIn("MutationObserver(", source)
        self.assertNotIn("addEventListener(", source)

    def test_motion_is_css_only_and_accessible(self):
        css = (WEB / "prismatic_motion_v1.css").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertIn("animation:none!important", css)
        self.assertIn("180ms", css)
        self.assertIn('#overlay .cloud-modal[role="dialog"]', css)\n        self.assertIn('.modal-layer .modal', css)\n        self.assertIn('translate:0 6px', css)

    def test_no_global_page_transition(self):
        css = (WEB / "prismatic_motion_v1.css").read_text(encoding="utf-8")
        for selector in ("#screen", "#view", ".fp-fin-page", ".main", ".layout"):
            self.assertNotIn(selector, css)

if __name__ == "__main__":
    unittest.main()
