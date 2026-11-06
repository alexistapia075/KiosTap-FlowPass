"""FlowPass Health synthetic record schema rehearsal.

SECURITY BOUNDARY
- This is NOT a production EHR or secure persistent medical record.
- Unconditionally creates a private SQLite :memory: database, NEVER a file.
- Only synthetic identifiers prefixed TEST- are accepted. No patient names,
  clinical text or personal identifiers; no migrations into KiosTap databases.
- The schema practices tenant-bound foreign keys, assigned-clinician checks,
  append-only observation corrections, unsigned note revisions and event auditing.
- To handle real health data requires an independently reviewed implementation
  with encryption, key management, retention, backup, clinical/legal validation.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from flowpass_health_core import Actor, ClinicalWorkflowError, validate_vitals

SAFE_ID = re.compile(r"^TEST-[a-zA-Z0-9_-]{2,64}$")
KINDS = frozenset({"reception", "nurse", "physician", "clinical_admin"})
EVENTS = frozenset({
    "encounter_opened", "vitals_recorded", "observation_corrected",
    "note_draft_created", "note_draft_revised",
})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_id(value: str, label: str) -> str:
    if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
        raise ClinicalWorkflowError(f"{label} debe ser un identificador ficticio TEST-")
    return value


def _scope(actor: Actor, clinic_id: str, *roles: str) -> None:
    if not isinstance(actor, Actor) or not actor.user_id or actor.clinic_id != clinic_id:
        raise ClinicalWorkflowError("Acceso entre clínicas denegado")
    if actor.role not in KINDS or (roles and actor.role not in roles):
        raise ClinicalWorkflowError("Perfil no autorizado")


@dataclass(frozen=True)
class StaffAssignment:
    nurse_id: str
    physician_id: str


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE patients(
    clinic_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (clinic_id, patient_id)
) STRICT;
CREATE TABLE encounters(
    clinic_id TEXT NOT NULL,
    encounter_id TEXT NOT NULL,
    patient_id TEXT NOT NULL,
    ticket_ref TEXT NOT NULL,
    nurse_id TEXT NOT NULL,
    physician_id TEXT NOT NULL,
    opened_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (clinic_id, encounter_id),
    UNIQUE (clinic_id, ticket_ref),
    FOREIGN KEY (clinic_id, patient_id)
      REFERENCES patients(clinic_id, patient_id)
) STRICT;
CREATE TABLE observations(
    clinic_id TEXT NOT NULL,
    observation_id TEXT NOT NULL,
    encounter_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    unit TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    recorded_by TEXT NOT NULL,
    supersedes_id TEXT,
    PRIMARY KEY (clinic_id, observation_id),
    FOREIGN KEY (clinic_id, encounter_id)
      REFERENCES encounters(clinic_id, encounter_id),
    FOREIGN KEY (clinic_id, supersedes_id)
      REFERENCES observations(clinic_id, observation_id)
) STRICT;
CREATE INDEX ix_clinical_observations
  ON observations(clinic_id, encounter_id, captured_at);
CREATE TABLE note_versions(
    clinic_id TEXT NOT NULL,
    note_version_id TEXT NOT NULL,
    encounter_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK(version > 0),
    authored_by TEXT NOT NULL,
    authored_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state = 'unsigned_draft'),
    objective_json TEXT NOT NULL,
    PRIMARY KEY (clinic_id, note_version_id),
    UNIQUE (clinic_id, encounter_id, version),
    FOREIGN KEY (clinic_id, encounter_id)
      REFERENCES encounters(clinic_id, encounter_id)
) STRICT;
CREATE TABLE clinical_access_audit(
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    clinic_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    subject_ref TEXT NOT NULL,
    happened_at TEXT NOT NULL
) STRICT;
CREATE INDEX ix_clinical_audit_clinic
  ON clinical_access_audit(clinic_id, event_id);
CREATE TRIGGER observations_no_update BEFORE UPDATE ON observations
BEGIN SELECT RAISE(ABORT, 'Observaciones inmutables'); END;
CREATE TRIGGER observations_no_delete BEFORE DELETE ON observations
BEGIN SELECT RAISE(ABORT, 'Observaciones inmutables'); END;
CREATE TRIGGER notes_no_update BEFORE UPDATE ON note_versions
BEGIN SELECT RAISE(ABORT, 'Versiones de nota inmutables'); END;
CREATE TRIGGER notes_no_delete BEFORE DELETE ON note_versions
BEGIN SELECT RAISE(ABORT, 'Versiones de nota inmutables'); END;
CREATE TRIGGER clinical_audit_no_update BEFORE UPDATE ON clinical_access_audit
BEGIN SELECT RAISE(ABORT, 'Auditoría inmutable'); END;
CREATE TRIGGER clinical_audit_no_delete BEFORE DELETE ON clinical_access_audit
BEGIN SELECT RAISE(ABORT, 'Auditoría inmutable'); END;
"""


class SyntheticRecordLab:
    """A private memory-only schema for testing record isolation.

    Never pass this connection to a production app, database or web endpoint.
    All public methods authenticate clinic and assignment using server-side Actor.
    """

    def __init__(self) -> None:
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        self._lock = threading.RLock()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _audit(self, actor: Actor, action: str, subject_ref: str) -> None:
        assert action in EVENTS
        self._db.execute(
            "INSERT INTO clinical_access_audit(clinic_id,actor_id,action,subject_ref,happened_at) VALUES(?,?,?,?,?)",
            (actor.clinic_id, actor.user_id, action, subject_ref, _now()),
        )

    def _get_assigned(self, actor: Actor, encounter_id: str, *roles: str) -> sqlite3.Row:
        _scope(actor, actor.clinic_id, *roles)
        row = self._db.execute(
            "SELECT * FROM encounters WHERE clinic_id=? AND encounter_id=?",
            (actor.clinic_id, encounter_id),
        ).fetchone()
        if row is None:
            raise ClinicalWorkflowError("Encuentro no encontrado")
        if actor.role == "nurse" and row["nurse_id"] != actor.user_id:
            raise ClinicalWorkflowError("Enfermería no asignada a este encuentro")
        if actor.role == "physician" and row["physician_id"] != actor.user_id:
            raise ClinicalWorkflowError("Médico no asignado a este encuentro")
        return row

    def open_encounter(self, actor: Actor, *, clinic_id: str, patient_id: str,
                       ticket_ref: str, assignment: StaffAssignment) -> str:
        _scope(actor, clinic_id, "reception")
        _safe_id(patient_id, "Paciente")
        _safe_id(ticket_ref, "Turno")
        if not isinstance(assignment, StaffAssignment) or not all(
            isinstance(x, str) and SAFE_ID.fullmatch(x)
            for x in (assignment.nurse_id, assignment.physician_id)
        ):
            raise ClinicalWorkflowError("Asignación sintética no válida")
        encounter_id = "TEST-" + uuid4().hex
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO patients(clinic_id,patient_id,created_at) VALUES(?,?,?)",
                (clinic_id, patient_id, _now()),
            )
            self._db.execute(
                """INSERT INTO encounters(clinic_id,encounter_id,patient_id,ticket_ref,
                    nurse_id,physician_id,opened_by,created_at)
                    VALUES(?,?,?,?,?,?,?,?)""",
                (clinic_id, encounter_id, patient_id, ticket_ref,
                 assignment.nurse_id, assignment.physician_id, actor.user_id, _now()),
            )
            self._audit(actor, "encounter_opened", encounter_id)
        return encounter_id

    def add_measurements(self, actor: Actor, encounter_id: str,
                         values: dict[str, Any]) -> list[str]:
        with self._lock, self._db:
            self._get_assigned(actor, encounter_id, "nurse")
            validated = validate_vitals(values)
            ids = []
            for kind, value, unit in validated:
                obs_id = "TEST-" + uuid4().hex
                self._db.execute(
                    """INSERT INTO observations(clinic_id,observation_id,encounter_id,
                      kind,value,unit,captured_at,recorded_by,supersedes_id)
                      VALUES(?,?,?,?,?,?,?,?,NULL)""",
                    (actor.clinic_id, obs_id, encounter_id, kind, value, unit,
                     _now(), actor.user_id),
                )
                ids.append(obs_id)
            self._audit(actor, "vitals_recorded", encounter_id)
            return ids

    def correct_measurement(self, actor: Actor, encounter_id: str,
                            original_id: str, replacement: Any) -> str:
        with self._lock, self._db:
            self._get_assigned(actor, encounter_id, "nurse")
            old = self._db.execute(
                """SELECT kind FROM observations
                   WHERE clinic_id=? AND encounter_id=? AND observation_id=?""",
                (actor.clinic_id, encounter_id, original_id),
            ).fetchone()
            if old is None:
                raise ClinicalWorkflowError("Medición no encontrada en este encuentro")
            if self._db.execute(
                "SELECT 1 FROM observations WHERE clinic_id=? AND supersedes_id=?",
                (actor.clinic_id, original_id),
            ).fetchone():
                raise ClinicalWorkflowError("Esta medición ya tiene una corrección")
            # A pressure reading belongs to a pair for validation; only this
            # measurement receives a new immutable revision.
            verification = {old["kind"]: replacement}
            if old["kind"] in ("systolic_mmhg", "diastolic_mmhg"):
                counterpart = ("diastolic_mmhg" if old["kind"] == "systolic_mmhg"
                               else "systolic_mmhg")
                matched = self._db.execute(
                    """SELECT value FROM observations WHERE clinic_id=? AND encounter_id=?
                       AND kind=? ORDER BY captured_at DESC, rowid DESC LIMIT 1""",
                    (actor.clinic_id, encounter_id, counterpart),
                ).fetchone()
                if matched is None:
                    raise ClinicalWorkflowError("Falta la medición complementaria de presión")
                verification[counterpart] = matched["value"]
            kind, value, unit = validate_vitals(verification)[0]
            new_id = "TEST-" + uuid4().hex
            self._db.execute(
                """INSERT INTO observations(clinic_id,observation_id,encounter_id,
                    kind,value,unit,captured_at,recorded_by,supersedes_id)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                (actor.clinic_id, new_id, encounter_id, kind, value, unit,
                 _now(), actor.user_id, original_id),
            )
            self._audit(actor, "observation_corrected", encounter_id)
            return new_id

    def list_observations(self, actor: Actor, encounter_id: str) -> list[dict[str, str]]:
        with self._lock:
            self._get_assigned(actor, encounter_id, "nurse", "physician")
            rows = self._db.execute(
                """SELECT observation_id,kind,value,unit,captured_at,recorded_by,supersedes_id
                   FROM observations WHERE clinic_id=? AND encounter_id=?
                   ORDER BY captured_at,observation_id""",
                (actor.clinic_id, encounter_id),
            ).fetchall()
            return [dict(row) for row in rows]

    def create_note_version(self, actor: Actor, encounter_id: str) -> dict[str, Any]:
        with self._lock, self._db:
            self._get_assigned(actor, encounter_id, "physician")
            values = self.list_observations(actor, encounter_id)
            if not values:
                raise ClinicalWorkflowError("No hay mediciones para la nota ficticia")
            next_version = self._db.execute(
                "SELECT COALESCE(MAX(version),0)+1 FROM note_versions WHERE clinic_id=? AND encounter_id=?",
                (actor.clinic_id, encounter_id),
            ).fetchone()[0]
            # This preview stores ONLY a snapshot of structured synthetic observations,
            # never an assessment, narrative, real prescription, or electronic signature.
            # The clinical draft shows only current readings. All superseded
            # measurements remain available in the immutable history.
            superseded = {x["supersedes_id"] for x in values if x["supersedes_id"]}
            objective = [
                {"code": x["kind"], "value": x["value"], "unit": x["unit"],
                 "observation_id": x["observation_id"]}
                for x in values if x["observation_id"] not in superseded
            ]
            note_id = "TEST-" + uuid4().hex
            self._db.execute(
                """INSERT INTO note_versions(clinic_id,note_version_id,encounter_id,version,
                    authored_by,authored_at,state,objective_json) VALUES(?,?,?,?,?,?,?,?)""",
                (actor.clinic_id, note_id, encounter_id, next_version, actor.user_id,
                 _now(), "unsigned_draft", json.dumps(objective, ensure_ascii=False)),
            )
            self._audit(actor, "note_draft_created" if next_version == 1 else "note_draft_revised", encounter_id)
            return {"note_version_id": note_id, "version": next_version,
                    "status": "unsigned_draft", "objective": objective,
                    "prescription": {"status": "not_created", "medications": []}}

    def list_note_versions(self, actor: Actor, encounter_id: str) -> list[dict[str, Any]]:
        with self._lock:
            self._get_assigned(actor, encounter_id, "physician")
            rows = self._db.execute(
                """SELECT note_version_id,version,authored_by,authored_at,state,objective_json
                   FROM note_versions WHERE clinic_id=? AND encounter_id=?
                   ORDER BY version""",
                (actor.clinic_id, encounter_id),
            ).fetchall()
            return [{
                "note_version_id": r["note_version_id"], "version": r["version"],
                "authored_by": r["authored_by"], "authored_at": r["authored_at"],
                "status": r["state"], "objective": json.loads(r["objective_json"]),
            } for r in rows]

    def audit_events(self, actor: Actor) -> list[dict[str, str]]:
        _scope(actor, actor.clinic_id, "clinical_admin")
        with self._lock:
            return [dict(row) for row in self._db.execute(
                """SELECT clinic_id,actor_id,action,subject_ref,happened_at
                   FROM clinical_access_audit WHERE clinic_id=? ORDER BY event_id""",
                (actor.clinic_id,),
            ).fetchall()]
