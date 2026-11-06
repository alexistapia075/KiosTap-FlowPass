"""Synthetic-only tests for FlowPass Health clinical workflow prototype."""
import unittest

from flowpass_health_core import (
    Actor,
    ClinicalWorkflow,
    ClinicalWorkflowError,
    READY,
    CONSULTING,
    validate_vitals,
)


class ClinicalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.system = ClinicalWorkflow()
        self.reception = Actor("clinic-A", "staff-1", "reception")
        self.nurse = Actor("clinic-A", "staff-2", "nurse")
        self.doctor = Actor("clinic-A", "staff-3", "physician")
        self.admin = Actor("clinic-A", "staff-4", "clinical_admin")
        self.external_nurse = Actor("clinic-B", "staff-5", "nurse")
        self.external_doctor = Actor("clinic-B", "staff-6", "physician")

    def visit(self, ticket="ticket-001"):
        return self.system.register_arrival(
            self.reception, patient_ref="synthetic-patient-001", ticket_ref=ticket,
            nurse_id=self.nurse.user_id, physician_id=self.doctor.user_id
        )["visit_id"]

    def test_end_to_end_preconsult_to_unsigned_doctor_note(self):
        visit_id = self.visit()
        self.assertEqual(self.system.start_triage(self.nurse, visit_id), "triage")
        result = self.system.record_vitals(self.nurse, visit_id, {
            "weight_kg": "68.5",
            "height_cm": 172,
            "temperature_c": "36.7",
            "heart_rate_bpm": 76,
            "respiratory_rate_bpm": 16,
            "oxygen_saturation_pct": 98,
            "systolic_mmhg": 120,
            "diastolic_mmhg": 80,
        })
        self.assertEqual(result, 8)
        self.assertEqual(self.system.finish_triage(self.nurse, visit_id), READY)
        self.assertEqual(self.system.start_consultation(self.doctor, visit_id), CONSULTING)
        with self.assertRaises(ClinicalWorkflowError):
            self.system.prepare_note_draft(self.doctor, visit_id)
        self.system.review_vitals(self.doctor, visit_id)
        note = self.system.prepare_note_draft(self.doctor, visit_id)
        self.assertEqual(note["status"], "unsigned_draft")
        self.assertEqual(note["prescription"], {"status": "not_created", "medications": []})
        self.assertEqual(note["assessment"], "")
        self.assertEqual(note["plan"], "")
        self.assertEqual(len(note["vitals"]), 8)
        self.assertTrue(all(m["captured_at"].endswith("+00:00") for m in note["vitals"]))
        self.assertEqual(len(self.system.audit_actions(self.admin)), 7)
        self.assertFalse(any("68.5" in str(e) for e in self.system.audit_actions(self.admin)))

    def test_reception_cannot_see_medical_observations(self):
        visit_id = self.visit()
        self.system.start_triage(self.nurse, visit_id)
        self.system.record_vitals(self.nurse, visit_id, {"temperature_c": "36.7"})
        public_view = self.system.get_visit(self.reception, visit_id)
        self.assertNotIn("observations", public_view)
        self.assertNotIn("patient_ref", public_view)
        self.assertIn("observations", self.system.get_visit(self.nurse, visit_id))

    def test_cross_clinic_access_denied(self):
        visit_id = self.visit()
        with self.assertRaisesRegex(ClinicalWorkflowError, "no encontrada"):
            self.system.start_triage(self.external_nurse, visit_id)
        with self.assertRaisesRegex(ClinicalWorkflowError, "no encontrada"):
            self.system.get_visit(self.external_doctor, visit_id)
        with self.assertRaises(ClinicalWorkflowError):
            self.system.get_visit(self.admin, "fake-visit-id")
        # Same ticket ref may be used by different clinics safely.
        b = Actor("clinic-B", "reception-B", "reception")
        self.assertTrue(self.system.register_arrival(b, "test-B", "ticket-001")["visit_id"])

    def test_duplicate_ticket_and_invalid_transitions(self):
        visit_id = self.visit()
        with self.assertRaisesRegex(ClinicalWorkflowError, "ya tiene"):
            self.visit()
        with self.assertRaises(ClinicalWorkflowError):
            self.system.start_consultation(self.doctor, visit_id)
        self.system.start_triage(self.nurse, visit_id)
        with self.assertRaises(ClinicalWorkflowError):
            self.system.finish_triage(self.nurse, visit_id)
        with self.assertRaises(ClinicalWorkflowError):
            self.system.start_triage(self.nurse, visit_id)

    def test_vital_data_validation_without_diagnostic_cutoffs(self):
        self.assertEqual(validate_vitals({"temperature_c": "39.7"})[0][1], "39.7")
        self.assertEqual(validate_vitals({"oxygen_saturation_pct": 89})[0][1], "89")
        for data in (
            {},
            {"temperature_c": None},
            {"weight_kg": -2},
            {"heart_rate_bpm": float("nan")},
            {"oxygen_saturation_pct": 102},
            {"systolic_mmhg": 120},
            {"temperature_c": "36.789"},
            {"wrong": 22},
        ):
            with self.subTest(data=data), self.assertRaises(ClinicalWorkflowError):
                validate_vitals(data)

    def test_nurse_cannot_authorize_note_and_medical_access_requires_role(self):
        visit_id = self.visit()
        with self.assertRaises(ClinicalWorkflowError):
            self.system.start_triage(self.reception, visit_id)
        self.system.start_triage(self.nurse, visit_id)
        self.system.record_vitals(self.nurse, visit_id, {"weight_kg": "63"})
        self.system.finish_triage(self.nurse, visit_id)
        self.system.start_consultation(self.doctor, visit_id)
        self.system.review_vitals(self.doctor, visit_id)
        with self.assertRaises(ClinicalWorkflowError):
            self.system.prepare_note_draft(self.nurse, visit_id)
        with self.assertRaises(ClinicalWorkflowError):
            self.system.audit_actions(self.reception)
        with self.assertRaises(ClinicalWorkflowError):
            self.system.record_vitals(self.nurse, visit_id, {"height_cm": 160})


if __name__ == "__main__":
    unittest.main()
