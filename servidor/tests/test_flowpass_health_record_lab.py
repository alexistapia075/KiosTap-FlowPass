"""Synthetic data only. This is a schema exercise, never a clinical record."""
import json
import sqlite3
import unittest

from flowpass_health_core import Actor, ClinicalWorkflowError
from flowpass_health_record_lab import StaffAssignment, SyntheticRecordLab


class RecordLabTests(unittest.TestCase):
    def setUp(self):
        self.lab = SyntheticRecordLab()
        self.reception_a = Actor("clinic-a", "TEST-reception-a", "reception")
        self.nurse_a = Actor("clinic-a", "TEST-nurse-a", "nurse")
        self.physician_a = Actor("clinic-a", "TEST-doctor-a", "physician")
        self.admin_a = Actor("clinic-a", "TEST-admin-a", "clinical_admin")
        self.nurse_other = Actor("clinic-a", "TEST-nurse-else", "nurse")
        self.physician_other = Actor("clinic-a", "TEST-doctor-else", "physician")
        self.admin_b = Actor("clinic-b", "TEST-admin-b", "clinical_admin")
        self.nurse_b = Actor("clinic-b", "TEST-nurse-b", "nurse")
        self.physician_b = Actor("clinic-b", "TEST-doctor-b", "physician")
        self.reception_b = Actor("clinic-b", "TEST-reception-b", "reception")

    def tearDown(self):
        self.lab.close()

    def open(self, actor=None, patient="TEST-patient-1", ticket="TEST-ticket-1", nurse=None, doctor=None):
        actor = actor or self.reception_a
        return self.lab.open_encounter(
            actor, clinic_id=actor.clinic_id, patient_id=patient, ticket_ref=ticket,
            assignment=StaffAssignment(
                nurse_id=nurse or ("TEST-nurse-b" if actor.clinic_id == "clinic-b" else "TEST-nurse-a"),
                physician_id=doctor or ("TEST-doctor-b" if actor.clinic_id == "clinic-b" else "TEST-doctor-a"),
            ),
        )

    def test_encounter_medications_locked_and_immutable_versions(self):
        encounter = self.open()
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.create_note_version(self.physician_a, encounter)
        obs = self.lab.add_measurements(self.nurse_a, encounter, {
            "weight_kg": "68.5", "temperature_c": "36.7",
            "systolic_mmhg": "120", "diastolic_mmhg": "80",
        })
        self.assertEqual(len(obs), 4)
        first = self.lab.create_note_version(self.physician_a, encounter)
        self.assertEqual(first["version"], 1)
        self.assertEqual(first["status"], "unsigned_draft")
        self.assertEqual(first["prescription"]["medications"], [])
        self.assertEqual(len(first["objective"]), 4)

        corrected = self.lab.correct_measurement(
            self.nurse_a, encounter, obs[1], "37.1"
        )
        stored = self.lab.list_observations(self.physician_a, encounter)
        self.assertEqual(len(stored), 5)
        self.assertEqual([x for x in stored if x["observation_id"] == corrected][0]["supersedes_id"], obs[1])
        self.assertEqual([x for x in stored if x["observation_id"] == obs[1]][0]["value"], "36.7")

        second = self.lab.create_note_version(self.physician_a, encounter)
        self.assertEqual(second["version"], 2)
        self.assertEqual(len(second["objective"]), 4)
        self.assertEqual([x for x in second["objective"] if x["code"] == "temperature_c"][0]["value"], "37.1")
        self.assertEqual(first["objective"][1]["value"], "36.7")
        self.assertEqual(len(self.lab.list_note_versions(self.physician_a, encounter)), 2)

        with self.assertRaisesRegex(sqlite3.IntegrityError, "inmutables"):
            self.lab._db.execute(
                "UPDATE observations SET value='-1' WHERE clinic_id=? AND observation_id=?",
                ("clinic-a", obs[1]),
            )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "inmutables"):
            self.lab._db.execute(
                "DELETE FROM note_versions WHERE clinic_id='clinic-a'"
            )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "inmutable"):
            self.lab._db.execute(
                "UPDATE clinical_access_audit SET action='none' WHERE clinic_id='clinic-a'"
            )

        audit = self.lab.audit_events(self.admin_a)
        self.assertTrue(any(x["action"] == "observation_corrected" for x in audit))
        self.assertFalse(any("36.7" in json.dumps(event) for event in audit))
        self.assertFalse(any("68.5" in json.dumps(event) for event in audit))
        self.assertFalse(any("37.1" in json.dumps(event) for event in audit))

    def test_tenant_isolation_and_team_assignment(self):
        a = self.open()
        b = self.open(actor=self.reception_b, patient="TEST-patient-1", ticket="TEST-ticket-1")
        self.assertNotEqual(a, b)
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.add_measurements(self.nurse_other, a, {"weight_kg": 64})
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.list_observations(self.physician_other, a)
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.list_observations(self.physician_b, a)
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.list_observations(self.reception_a, a)
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.list_observations(self.admin_a, a)
        self.lab.add_measurements(self.nurse_b, b, {"weight_kg": "63"})
        self.assertEqual(self.lab.list_observations(self.physician_a, a), [])
        self.assertEqual(len(self.lab.list_observations(self.physician_b, b)), 1)
        self.assertEqual(len(self.lab.audit_events(self.admin_b)), 2)
        self.assertEqual(len(self.lab.audit_events(self.admin_a)), 1)
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.audit_events(self.reception_a)

    def test_no_patient_identity_and_no_cross_tenant_foreign_keys(self):
        with self.assertRaisesRegex(ClinicalWorkflowError, "TEST-"):
            self.open(patient="Nombre paciente real")
        with self.assertRaisesRegex(ClinicalWorkflowError, "TEST-"):
            self.open(ticket="004")
        with self.assertRaisesRegex(ClinicalWorkflowError, "Asignación sintética"):
            self.open(nurse="nurse-normal")
        a = self.open()
        with self.assertRaises(sqlite3.IntegrityError):
            self.lab._db.execute(
                """INSERT INTO observations(clinic_id,observation_id,encounter_id,
                   kind,value,unit,captured_at,recorded_by)
                   VALUES(?,?,?,?,?,?,?,?)""",
                ("clinic-b", "TEST-foreign", a, "weight_kg", "55", "kg", "now", "TEST-nurse-b"),
            )
        with self.assertRaises(sqlite3.IntegrityError):
            self.lab._db.execute(
                """INSERT INTO encounters(clinic_id,encounter_id,patient_id,ticket_ref,
                   nurse_id,physician_id,opened_by,created_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                ("clinic-b", "TEST-foreign", "TEST-patient-not-found", "TEST-ticket2",
                 "TEST-nurse-b", "TEST-doctor-b", "TEST-reception-b", "now"),
            )

    def test_duplicate_tickets_and_rollback_on_invalid_observations(self):
        encounter = self.open()
        with self.assertRaises(sqlite3.IntegrityError):
            self.open(ticket="TEST-ticket-1")
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.add_measurements(self.nurse_a, encounter, {
                "weight_kg": "70", "oxygen_saturation_pct": 121,
            })
        self.assertEqual(self.lab.list_observations(self.physician_a, encounter), [])
        ids = self.lab.add_measurements(self.nurse_a, encounter, {
            "systolic_mmhg": 120, "diastolic_mmhg": 80,
        })
        corrected = self.lab.correct_measurement(self.nurse_a, encounter, ids[0], 122)
        self.assertEqual(len(self.lab.list_observations(self.physician_a, encounter)), 3)
        self.assertNotEqual(corrected, ids[0])
        with self.assertRaises(ClinicalWorkflowError):
            self.lab.correct_measurement(self.nurse_a, encounter, ids[0], 124)

    def test_memory_database_not_persistent(self):
        self.assertEqual(
            [r[2] for r in self.lab._db.execute("PRAGMA database_list").fetchall()],
            [""],
        )
        self.open()
        other = SyntheticRecordLab()
        try:
            self.assertEqual(other._db.execute("SELECT COUNT(*) FROM patients").fetchone()[0], 0)
            self.assertEqual(other._db.execute("SELECT COUNT(*) FROM encounters").fetchone()[0], 0)
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main()
