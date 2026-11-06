"""Guarantee the Health simulation cannot be registered in production or Render."""
import unittest

from flowpass_health_demo import attach_flowpass_health_demo, demo_enabled


class HealthDemoGateTests(unittest.TestCase):

    def test_default_disabled(self):
        self.assertFalse(demo_enabled('pilot', '0'))
        self.assertFalse(demo_enabled('pilot', ''))
        self.assertFalse(demo_enabled('production', '1'))
        self.assertFalse(demo_enabled('', '1'))
        self.assertFalse(demo_enabled('pilot', '1', hosted=True))
        self.assertFalse(demo_enabled('production', '1', hosted=True))
        self.assertTrue(demo_enabled('pilot', '1', hosted=False))

    def test_disabled_branch_registers_no_routes_and_needs_no_fastapi(self):
        for mode, flag, hosted in (
            ('production', '1', False),
            ('pilot', '0', False),
            ('pilot', '1', True),
        ):
            with self.subTest(mode=mode, flag=flag, hosted=hosted):
                self.assertFalse(
                    attach_flowpass_health_demo(
                        None, None, None, mode=mode, flag=flag, hosted=hosted
                    )
                )

    def test_dev_routes_are_authenticated_and_nostore(self):
        # FastAPI is imported lazily inside the enabled branch.
        try:
            from fastapi import FastAPI, HTTPException
            from fastapi.testclient import TestClient
        except ImportError:
            self.skipTest('FastAPI/HTTPX are not installed for the route integration test')
        from pathlib import Path

        app = FastAPI()
        def check_login(req):
            if req.headers.get('X-Preview-Auth') != 'synthetic-test':
                raise HTTPException(401, 'Login required')
            return {'id': 'synthetic-developer'}

        self.assertTrue(
            attach_flowpass_health_demo(
                app,
                check_login,
                Path(__file__).resolve().parents[1] / 'web',
                mode='pilot',
                flag='1',
                roster_json='[{"user_id":"synthetic-developer","clinic_id":"test-clinic","role":"reception"},{"user_id":"test-nurse","clinic_id":"test-clinic","role":"nurse"},{"user_id":"test-physician","clinic_id":"test-clinic","role":"physician"}]',
            )
        )
        client = TestClient(app)
        self.assertEqual(client.get('/api/flowpass-health/demo-enabled').status_code, 401)
        response = client.get('/api/flowpass-health/demo-enabled', headers={'X-Preview-Auth': 'synthetic-test'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'enabled': True, 'synthetic_only': True})
        for uri in ('/flowpass-health-demo', '/flowpass_health_workflow.js', '/flowpass_health_demo.css'):
            self.assertEqual(client.get(uri).status_code, 401, uri)
            response = client.get(uri, headers={'X-Preview-Auth': 'synthetic-test'})
            self.assertEqual(response.status_code, 200, uri)
            self.assertIn('no-store', response.headers['cache-control'])
            self.assertIn('noindex', response.headers['x-robots-tag'])


if __name__ == '__main__':
    unittest.main()
