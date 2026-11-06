"""Integration checks for the local-only, synthetic clinical API.

No patient information or persistent databases used.
"""
import json
import unittest
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from flowpass_health_demo import attach_flowpass_health_demo
from flowpass_health_core import ClinicalWorkflow


STAFF = [
    {"user_id": "a-recep", "clinic_id": "clinic-alpha", "role": "reception"},
    {"user_id": "a-nurse", "clinic_id": "clinic-alpha", "role": "nurse"},
    {"user_id": "a-nurse-2", "clinic_id": "clinic-alpha", "role": "nurse"},
    {"user_id": "a-doctor", "clinic_id": "clinic-alpha", "role": "physician"},
    {"user_id": "a-doctor-2", "clinic_id": "clinic-alpha", "role": "physician"},
    {"user_id": "b-recep", "clinic_id": "clinic-beta", "role": "reception"},
    {"user_id": "b-nurse", "clinic_id": "clinic-beta", "role": "nurse"},
    {"user_id": "b-doctor", "clinic_id": "clinic-beta", "role": "physician"},
]


class HealthDemoAPITests(unittest.TestCase):
    def setUp(self):
        app=FastAPI()

        def require_login(req):
            user=req.headers.get("X-Synthetic-Test-User", "")
            if not user:
                raise HTTPException(401, "No session")
            return {"id": user}

        result=attach_flowpass_health_demo(
            app, require_login, Path(__file__).resolve().parents[1]/"web",
            mode="pilot", flag="1", hosted=False, roster_json=json.dumps(STAFF),
        )
        self.assertTrue(result)
        self.client=TestClient(app)

    def request(self, who, method, path, json_body=None):
        headers={"X-Synthetic-Test-User": who} if who else {}
        return self.client.request(method,path,headers=headers,json=json_body)

    def create(self):
        res=self.request("a-recep","POST","/api/flowpass-health/demo/visits",
                         {"nurse_id":"a-nurse","physician_id":"a-doctor"})
        self.assertEqual(res.status_code,201,res.text)
        self.assertTrue(res.json()["visit_id"])
        self.assertTrue(res.json()["ticket_ref"].startswith("TEST-"))
        self.assertIn("no-store",res.headers["cache-control"])
        return res.json()["visit_id"]

    def test_end_to_end_roles_and_medical_note(self):
        id=self.create()
        root="/api/flowpass-health/demo/visits/"+id
        self.assertEqual(self.request("a-recep","GET",root).json().keys(),
                         {"visit_id","ticket_ref","status"})
        self.assertEqual(len(self.request("a-nurse","GET","/api/flowpass-health/demo/visits").json()["visits"]),1)
        self.assertEqual(len(self.request("a-doctor","GET","/api/flowpass-health/demo/visits").json()["visits"]),1)
        self.assertEqual(self.request("a-doctor","POST",root+"/start-consultation",{}).status_code,409)
        self.assertEqual(self.request("a-nurse","POST",root+"/start-triage",{}).status_code,200)
        # The server rejects invalid measurements without completing the visit.
        rejected=self.request("a-nurse","POST",root+"/complete-triage",
                              {"measurements":{"systolic_mmhg":120}})
        self.assertEqual(rejected.status_code,422)
        self.assertEqual(self.request("a-nurse","GET",root).json()["status"],"triage")
        completed=self.request("a-nurse","POST",root+"/complete-triage",
                               {"measurements":{
                                   "temperature_c":"36.7","oxygen_saturation_pct":"98",
                                   "systolic_mmhg":120,"diastolic_mmhg":80,
                               }})
        self.assertEqual(completed.status_code,200,completed.text)
        self.assertEqual(completed.json()["status"],"ready_for_physician")
        self.assertEqual(self.request("a-nurse","GET",root).json()["observations"][0]["unit"],"°C")
        self.assertEqual(self.request("a-recep","GET",root).json().get("observations"),None)
        self.assertEqual(self.request("a-doctor","POST",root+"/start-consultation",{}).status_code,200)
        self.assertEqual(self.request("a-doctor","POST",root+"/prepare-note",{}).status_code,409)
        self.assertEqual(self.request("a-doctor","POST",root+"/review-vitals",{}).status_code,200)
        draft=self.request("a-doctor","POST",root+"/prepare-note",{})
        self.assertEqual(draft.status_code,200,draft.text)
        document=draft.json()
        self.assertEqual(document["status"],"unsigned_draft")
        self.assertEqual(document["prescription"],{"status":"not_created","medications":[]})
        self.assertEqual(len(document["vitals"]),4)
        self.assertFalse(any(k in document for k in ("signature","signed_at","diagnosis_code")))
        self.assertEqual(self.request("a-nurse","POST",root+"/prepare-note",{}).status_code,403)

    def test_wrong_staff_and_other_clinic_cannot_find_visit(self):
        id=self.create()
        root="/api/flowpass-health/demo/visits/"+id
        for user in ("a-doctor-2","a-nurse-2"):
            self.assertEqual(self.request(user,"GET","/api/flowpass-health/demo/visits").json()["visits"],[])
            self.assertEqual(self.request(user,"GET",root).status_code,403)
        self.assertEqual(self.request("b-doctor","GET",root).status_code,404)
        self.assertEqual(self.request("b-nurse","POST",root+"/start-triage",{}).status_code,404)
        self.assertEqual(self.request("b-recep","GET","/api/flowpass-health/demo/visits").json()["visits"],[])
        new_b=self.request("b-recep","POST","/api/flowpass-health/demo/visits",
                           {"nurse_id":"b-nurse","physician_id":"b-doctor"})
        self.assertEqual(new_b.status_code,201)
        self.assertEqual(self.request("a-recep","GET","/api/flowpass-health/demo/visits").json()["visits"][0]["visit_id"],id)
        self.assertEqual(len(self.request("a-recep","GET","/api/flowpass-health/demo/visits").json()["visits"]),1)

    def test_roster_rejects_invalid_assignment_and_patient_identity_input(self):
        bad=self.request("a-recep","POST","/api/flowpass-health/demo/visits",
                         {"nurse_id":"b-nurse","physician_id":"a-doctor"})
        self.assertEqual(bad.status_code,422)
        extra=self.request("a-recep","POST","/api/flowpass-health/demo/visits",
                           {"nurse_id":"a-nurse","physician_id":"a-doctor","name":"UNSAFE NAME"})
        self.assertEqual(extra.status_code,422)
        self.assertEqual(self.request("a-doctor","POST","/api/flowpass-health/demo/visits",
                                      {"nurse_id":"a-nurse","physician_id":"a-doctor"}).status_code,403)
        self.assertEqual(self.request("outsider","GET","/api/flowpass-health/demo/session").status_code,403)
        self.assertEqual(self.request("", "GET","/api/flowpass-health/demo/session").status_code,401)
        self.assertEqual(self.request("a-recep","GET","/api/flowpass-health/demo/session").json()["role"],"reception")
        self.assertEqual(self.request("a-doctor","GET","/api/flowpass-health/demo/session").json()["team"],{"nurses":[],"physicians":[]})

    def test_integrated_record_history_corrections_and_unsigned_versions(self):
        visit=self.create()
        base="/api/flowpass-health/demo/visits/"+visit
        history=base+"/history"
        self.assertEqual(self.request("a-recep","GET",history).status_code,403)
        self.assertEqual(self.request("a-nurse-2","GET",history).status_code,403)
        self.assertEqual(self.request("b-doctor","GET",history).status_code,404)
        self.assertEqual(self.request("a-nurse","POST",base+"/start-triage",{}).status_code,200)
        self.assertEqual(self.request("a-nurse","POST",base+"/complete-triage",{
            "measurements":{"temperature_c":"36.5","systolic_mmhg":120,
                            "diastolic_mmhg":80}
        }).status_code,200)
        nursing=self.request("a-nurse","GET",history)
        self.assertEqual(nursing.status_code,200,nursing.text)
        self.assertEqual(len(nursing.json()["observations"]),3)
        self.assertEqual(nursing.json()["note_versions"],[])
        self.assertTrue(all(x["observation_id"].startswith("TEST-")
                            for x in nursing.json()["observations"]))
        first_id=next(x["observation_id"] for x in nursing.json()["observations"]
                      if x["kind"]=="temperature_c")
        correction=self.request("a-nurse","POST",base+"/corrections",
            {"original_id":first_id,"replacement":"37.1"})
        self.assertEqual(correction.status_code,200,correction.text)
        self.assertTrue(correction.json()["observation_id"].startswith("TEST-"))
        self.assertEqual(self.request("a-nurse","POST",base+"/corrections",
            {"original_id":first_id,"replacement":"37.4"}).status_code,409)
        self.assertEqual(self.request("a-doctor","POST",base+"/corrections",
            {"original_id":first_id,"replacement":"37.2"}).status_code,403)
        self.assertEqual(self.request("b-nurse","POST",base+"/corrections",
            {"original_id":first_id,"replacement":"37.2"}).status_code,404)
        self.assertEqual(self.request("a-doctor","POST",base+"/start-consultation",{}).status_code,200)
        self.assertEqual(self.request("a-doctor","POST",base+"/review-vitals",{}).status_code,200)
        draft=self.request("a-doctor","POST",base+"/prepare-note",{})
        self.assertEqual(draft.status_code,200,draft.text)
        self.assertEqual(draft.json()["version"],1)
        values={v["code"]:v["value"] for v in draft.json()["vitals"]}
        self.assertEqual(values["temperature_c"],"37.1")
        self.assertEqual(len(values),3)
        self.assertEqual(draft.json()["status"],"unsigned_draft")
        self.assertEqual(draft.json()["prescription"]["medications"],[])
        draft2=self.request("a-doctor","POST",base+"/prepare-note",{})
        self.assertEqual(draft2.json()["version"],2)
        physician_history=self.request("a-doctor","GET",history)
        self.assertEqual(len(physician_history.json()["observations"]),4)
        self.assertEqual(len(physician_history.json()["note_versions"]),2)
        self.assertEqual(physician_history.json()["note_versions"][0]["version"],1)
        self.assertEqual(self.request("a-nurse","GET",history).json()["note_versions"],[])

    def test_invalid_vitals_do_not_leave_partial_record(self):
        visit=self.create()
        base="/api/flowpass-health/demo/visits/"+visit
        self.request("a-nurse","POST",base+"/start-triage",{})
        failed=self.request("a-nurse","POST",base+"/complete-triage",{
            "measurements":{"temperature_c":"36.7","oxygen_saturation_pct":112}
        })
        self.assertEqual(failed.status_code,422)
        result=self.request("a-nurse","GET",base+"/history")
        self.assertEqual(result.json()["observations"],[])
        self.assertEqual(self.request("a-nurse","GET",base).json()["status"],"triage")

    def test_no_external_urls_and_private_headers(self):
        for user in (None,"outsider"):
            for route in ("/flowpass-health-demo","/flowpass_health_workflow.js","/flowpass_health_demo.css"):
                response=self.request(user,"GET",route)
                self.assertEqual(response.status_code,401 if user is None else 403)
        for route in ("/flowpass-health-demo","/flowpass_health_workflow.js","/flowpass_health_demo.css"):
            response=self.request("a-doctor","GET",route)
            self.assertEqual(response.status_code,200)
            self.assertIn("no-store",response.headers["cache-control"])
            self.assertIn("noindex",response.headers["x-robots-tag"])

    def test_disabled_environments_create_no_routes(self):
        for mode, hosted, flag in (("production",False,"1"),("pilot",True,"1"),("pilot",False,"0")):
            app=FastAPI()
            self.assertFalse(attach_flowpass_health_demo(app,None,None,mode=mode,hosted=hosted,flag=flag,roster_json=json.dumps(STAFF)))
            client=TestClient(app)
            self.assertEqual(client.get("/api/flowpass-health/demo/session").status_code,404)


if __name__=="__main__":
    unittest.main()
