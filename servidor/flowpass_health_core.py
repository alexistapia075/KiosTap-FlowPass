"""FlowPass Health: isolated, memory-only clinical workflow prototype.

NOT wired to the production API, database or browser. This module intentionally
does not persist patient data, issue prescriptions, sign notes, or claim EHR
regulatory compliance. Use synthetic identifiers and measurements in tests.
The authenticated server must supply Actor; never accept role/clinic from a client.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from threading import RLock
from typing import Any
from uuid import uuid4


ROLE_RECEPTION = "reception"
ROLE_NURSE = "nurse"
ROLE_PHYSICIAN = "physician"
ROLE_ADMIN = "clinical_admin"
ALLOWED_ROLES = frozenset((ROLE_RECEPTION, ROLE_NURSE, ROLE_PHYSICIAN, ROLE_ADMIN))

WAITING = "waiting"
TRIAGE = "triage"
READY = "ready_for_physician"
CONSULTING = "in_consultation"

# Display units are explicit: no unit conversion or medical interpretation.
UNITS = {
    "weight_kg": "kg",
    "height_cm": "cm",
    "temperature_c": "°C",
    "heart_rate_bpm": "lpm",
    "respiratory_rate_bpm": "rpm",
    "oxygen_saturation_pct": "%",
    "systolic_mmhg": "mmHg",
    "diastolic_mmhg": "mmHg",
}


class ClinicalWorkflowError(ValueError):
    """Expected workflow, validation or authorization error."""


@dataclass(frozen=True)
class Actor:
    clinic_id: str
    user_id: str
    role: str


@dataclass(frozen=True)
class Observation:
    kind: str
    value: str
    unit: str
    captured_at: str
    recorded_by: str


@dataclass
class Visit:
    clinic_id: str
    patient_ref: str
    ticket_ref: str
    assigned_nurse: str | None = None
    assigned_physician: str | None = None
    id: str = field(default_factory=lambda: str(uuid4()))
    status: str = WAITING
    observations: list[Observation] = field(default_factory=list)
    reviewed_by: str | None = None
    reviewed_at: str | None = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 120:
        raise ClinicalWorkflowError(f"{field_name} inválido")
    if any(ord(ch) < 33 for ch in value):
        raise ClinicalWorkflowError(f"{field_name} inválido")
    return value


def validate_vitals(values: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Validate format and units, never determine whether a patient is healthy.

    No clinical 'normal' ranges are encoded here. Even unusual measurements
    require a clinician's judgement, not silent correction by software.
    """
    if not isinstance(values, dict) or not values:
        raise ClinicalWorkflowError("Se necesita al menos una medición")
    if not set(values).issubset(UNITS):
        raise ClinicalWorkflowError("Tipo de medición no admitido")
    has_sys = "systolic_mmhg" in values
    has_dia = "diastolic_mmhg" in values
    if has_sys != has_dia:
        raise ClinicalWorkflowError("Registra ambos valores de presión arterial")
    result: list[tuple[str, str, str]] = []
    for key, raw in values.items():
        if isinstance(raw, bool) or raw is None:
            raise ClinicalWorkflowError(f"Valor inválido: {key}")
        try:
            number = Decimal(str(raw).strip())
        except (InvalidOperation, ValueError):
            raise ClinicalWorkflowError(f"Valor inválido: {key}") from None
        if not number.is_finite() or number <= 0:
            raise ClinicalWorkflowError(f"Valor inválido: {key}")
        if key == "oxygen_saturation_pct" and number > 100:
            raise ClinicalWorkflowError("La saturación se registra en porcentaje")
        if number.as_tuple().exponent < -2:
            raise ClinicalWorkflowError(f"Usa máximo dos decimales: {key}")
        result.append((key, format(number, "f"), UNITS[key]))
    return result


class ClinicalWorkflow:
    """An isolated workflow, with explicit organization and server-side role scope."""

    def __init__(self) -> None:
        self._visits: dict[tuple[str, str], Visit] = {}
        self._audit: list[dict[str, str]] = []
        self._lock = RLock()

    @staticmethod
    def _authorize(actor: Actor, clinic_id: str, *roles: str) -> None:
        if not isinstance(actor, Actor) or actor.role not in ALLOWED_ROLES:
            raise ClinicalWorkflowError("Rol clínico no válido")
        if actor.clinic_id != clinic_id:
            raise ClinicalWorkflowError("Acceso entre clínicas denegado")
        if actor.role not in roles:
            raise ClinicalWorkflowError("Este perfil no puede realizar la acción")

    def _event(self, actor: Actor, visit: Visit, action: str) -> None:
        # Never put names, medical observations, or clinical text in audit logs.
        self._audit.append({
            "clinic_id": visit.clinic_id,
            "visit_id": visit.id,
            "actor_id": actor.user_id,
            "action": action,
            "timestamp": _now(),
        })

    def _visit(self, actor: Actor, visit_id: str, *roles: str) -> Visit:
        self._authorize(actor, actor.clinic_id, *roles)
        key = (actor.clinic_id, visit_id)
        visit = self._visits.get(key)
        if not visit:
            raise ClinicalWorkflowError("Visita no encontrada en esta clínica")
        return visit

    def register_arrival(self, actor: Actor, patient_ref: str, ticket_ref: str, *, nurse_id: str | None = None, physician_id: str | None = None) -> dict[str, str]:
        self._authorize(actor, actor.clinic_id, ROLE_RECEPTION, ROLE_ADMIN)
        _clean_identifier(patient_ref, "Paciente")
        _clean_identifier(ticket_ref, "Turno")
        if nurse_id is not None: _clean_identifier(nurse_id, "Enfermería")
        if physician_id is not None: _clean_identifier(physician_id, "Médico")
        with self._lock:
            for visit in self._visits.values():
                if (visit.clinic_id == actor.clinic_id
                        and visit.ticket_ref == ticket_ref):
                    raise ClinicalWorkflowError("Este turno ya tiene una visita clínica")
            visit = Visit(clinic_id=actor.clinic_id, patient_ref=patient_ref, ticket_ref=ticket_ref,
                          assigned_nurse=nurse_id, assigned_physician=physician_id)
            self._visits[(visit.clinic_id, visit.id)] = visit
            self._event(actor, visit, "arrival_registered")
            return {"visit_id": visit.id, "status": visit.status, "ticket_ref": visit.ticket_ref}

    @staticmethod
    def _require_care_assignment(actor: Actor, visit: Visit) -> None:
        if actor.role == ROLE_NURSE and visit.assigned_nurse != actor.user_id:
            raise ClinicalWorkflowError("La visita no está asignada a esta enfermería")
        if actor.role == ROLE_PHYSICIAN and visit.assigned_physician != actor.user_id:
            raise ClinicalWorkflowError("La consulta no está asignada a este médico")

    def list_visits(self, actor: Actor) -> list[dict[str, str]]:
        self._authorize(actor, actor.clinic_id, *tuple(ALLOWED_ROLES))
        with self._lock:
            rows = [
                {"visit_id": v.id, "ticket_ref": v.ticket_ref, "status": v.status}
                for v in self._visits.values()
                if v.clinic_id == actor.clinic_id
                and (actor.role in (ROLE_RECEPTION, ROLE_ADMIN)
                     or (actor.role == ROLE_NURSE and v.assigned_nurse == actor.user_id)
                     or (actor.role == ROLE_PHYSICIAN and v.assigned_physician == actor.user_id))
            ]
            return sorted(rows, key=lambda row: row["ticket_ref"])

    def start_triage(self, actor: Actor, visit_id: str) -> str:
        with self._lock:
            visit = self._visit(actor, visit_id, ROLE_NURSE)
            self._require_care_assignment(actor, visit)
            if visit.status != WAITING:
                raise ClinicalWorkflowError("Esta visita no está esperando preconsulta")
            visit.status = TRIAGE
            self._event(actor, visit, "triage_started")
            return visit.status

    def record_vitals(self, actor: Actor, visit_id: str, measurements: dict[str, Any]) -> int:
        with self._lock:
            visit = self._visit(actor, visit_id, ROLE_NURSE)
            self._require_care_assignment(actor, visit)
            validated = validate_vitals(measurements)
            if visit.status != TRIAGE:
                raise ClinicalWorkflowError("Solo se registran signos vitales durante la preconsulta")
            timestamp = _now()
            for key, value, unit in validated:
                visit.observations.append(Observation(key, value, unit, timestamp, actor.user_id))
            self._event(actor, visit, "vitals_recorded")
            return len(visit.observations)

    def finish_triage(self, actor: Actor, visit_id: str) -> str:
        with self._lock:
            visit = self._visit(actor, visit_id, ROLE_NURSE)
            self._require_care_assignment(actor, visit)
            if visit.status != TRIAGE or not visit.observations:
                raise ClinicalWorkflowError("Primero registra mediciones de preconsulta")
            visit.status = READY
            self._event(actor, visit, "triage_completed")
            return visit.status

    def start_consultation(self, actor: Actor, visit_id: str) -> str:
        with self._lock:
            visit = self._visit(actor, visit_id, ROLE_PHYSICIAN)
            self._require_care_assignment(actor, visit)
            if visit.status != READY:
                raise ClinicalWorkflowError("La preconsulta todavía no está lista")
            visit.status = CONSULTING
            self._event(actor, visit, "consultation_started")
            return visit.status

    def review_vitals(self, actor: Actor, visit_id: str) -> dict[str, str]:
        with self._lock:
            visit = self._visit(actor, visit_id, ROLE_PHYSICIAN)
            self._require_care_assignment(actor, visit)
            if visit.status != CONSULTING:
                raise ClinicalWorkflowError("Inicia la consulta antes de revisar mediciones")
            visit.reviewed_by = actor.user_id
            visit.reviewed_at = _now()
            self._event(actor, visit, "vitals_reviewed")
            return {"reviewed_by": visit.reviewed_by, "reviewed_at": visit.reviewed_at}

    def get_visit(self, actor: Actor, visit_id: str) -> dict[str, Any]:
        with self._lock:
            visit = self._visit(actor, visit_id, *tuple(ALLOWED_ROLES))
            self._require_care_assignment(actor, visit)
            result: dict[str, Any] = {
                "visit_id": visit.id, "ticket_ref": visit.ticket_ref,
                "status": visit.status,
            }
            # Reception does not receive clinical measurements or patient history.
            if actor.role in (ROLE_NURSE, ROLE_PHYSICIAN):
                result["observations"] = [
                    {"kind": o.kind, "value": o.value, "unit": o.unit,
                     "captured_at": o.captured_at, "recorded_by": o.recorded_by}
                    for o in visit.observations
                ]
            if actor.role == ROLE_PHYSICIAN:
                result["patient_ref"] = visit.patient_ref
                result["reviewed_by"] = visit.reviewed_by
            return result

    def prepare_note_draft(self, actor: Actor, visit_id: str) -> dict[str, Any]:
        with self._lock:
            visit = self._visit(actor, visit_id, ROLE_PHYSICIAN)
            self._require_care_assignment(actor, visit)
            if visit.status != CONSULTING or visit.reviewed_by != actor.user_id:
                raise ClinicalWorkflowError("El médico debe revisar los signos vitales")
            self._event(actor, visit, "draft_prepared")
            # The prescription is NOT part of the automatic note and is never issued.
            return {
                "visit_id": visit.id,
                "patient_ref": visit.patient_ref,
                "created_by": actor.user_id,
                "vitals": [
                    {"code": obs.kind, "value": obs.value, "unit": obs.unit,
                     "captured_at": obs.captured_at}
                    for obs in visit.observations
                ],
                "subjective": "",
                "objective": "",
                "assessment": "",
                "plan": "",
                "status": "unsigned_draft",
                "prescription": {"status": "not_created", "medications": []},
            }

    def complete_triage(self, actor: Actor, visit_id: str, measurements: dict[str, Any]) -> str:
        """Validate and complete preconsultation atomically: no half-saved vitals."""
        with self._lock:
            visit = self._visit(actor, visit_id, ROLE_NURSE)
            self._require_care_assignment(actor, visit)
            if visit.status != TRIAGE:
                raise ClinicalWorkflowError("La preconsulta no está activa")
            validated = validate_vitals(measurements)
            timestamp = _now()
            visit.observations.extend(
                Observation(key, value, unit, timestamp, actor.user_id)
                for key, value, unit in validated
            )
            visit.status = READY
            self._event(actor, visit, "triage_completed")
            return visit.status

    def audit_actions(self, actor: Actor) -> list[dict[str, str]]:
        self._authorize(actor, actor.clinic_id, ROLE_ADMIN)
        with self._lock:
            return [dict(row) for row in self._audit if row["clinic_id"] == actor.clinic_id]
