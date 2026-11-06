"""Local-only synthetic clinical workflow API; never a real medical record system.

This adapter is registered only by the same double-gated local FlowPass Health
preview. All clinicians and clinic memberships come from a server-owned
developer fixture. The browser cannot choose or impersonate clinical roles.
No real FlowPass tickets, patients, or medical databases are read.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
from collections import defaultdict
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from flowpass_health_record_lab import SyntheticRecordLab, StaffAssignment
from flowpass_health_core import (
    ALLOWED_ROLES, Actor, ClinicalWorkflow, ClinicalWorkflowError,
    ROLE_NURSE, ROLE_PHYSICIAN, ROLE_RECEPTION,
)

_MAX_VISITS_PER_CLINIC = 80
_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{3,90}$")


class ClinicalDemoRoster:
    """Map authenticated, test-only users to exactly one clinical role and clinic."""

    def __init__(self, raw: str) -> None:
        try:
            members = json.loads(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError("El personal clínico ficticio no está configurado") from exc
        if not isinstance(members, list) or not 3 <= len(members) <= 60:
            raise ValueError("Se requieren entre 3 y 60 profesionales ficticios")
        self._by_user: dict[str, Actor] = {}
        self._by_clinic: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        for item in members:
            if not isinstance(item, dict) or set(item) != {"user_id", "clinic_id", "role"}:
                raise ValueError("Formato inválido del personal clínico ficticio")
            user_id, clinic_id, role = (item["user_id"], item["clinic_id"], item["role"])
            if not isinstance(user_id, str) or not _ID_PATTERN.fullmatch(user_id):
                raise ValueError("Identificador de cuenta inválido")
            if not isinstance(clinic_id, str) or not _ID_PATTERN.fullmatch(clinic_id):
                raise ValueError("Identificador de clínica inválido")
            if role not in ALLOWED_ROLES or user_id in self._by_user:
                raise ValueError("Rol inválido o usuario clínico duplicado")
            self._by_user[user_id] = Actor(clinic_id=clinic_id, user_id=user_id, role=role)
            self._by_clinic[clinic_id][role].append(user_id)

        for clinic_id, group in self._by_clinic.items():
            for required in (ROLE_RECEPTION, ROLE_NURSE, ROLE_PHYSICIAN):
                if not group.get(required):
                    raise ValueError("Cada clínica ficticia requiere recepción, enfermería y médico: " + clinic_id)

    def actor(self, authenticated_user_id: str) -> Actor:
        actor = self._by_user.get(authenticated_user_id)
        if actor is None:
            raise HTTPException(403, "No perteneces al laboratorio clínico local")
        return actor

    def team(self, actor: Actor) -> dict[str, list[str]]:
        group = self._by_clinic[actor.clinic_id]
        if actor.role != ROLE_RECEPTION:
            return {"nurses": [], "physicians": []}
        return {
            "nurses": list(group[ROLE_NURSE]),
            "physicians": list(group[ROLE_PHYSICIAN]),
        }

    def verify_staff(self, actor: Actor, nurse_id: str, physician_id: str) -> None:
        group = self._by_clinic[actor.clinic_id]
        if nurse_id not in group[ROLE_NURSE] or physician_id not in group[ROLE_PHYSICIAN]:
            raise HTTPException(422, "Profesionales ficticios no autorizados en esta clínica")


class AssignVisitInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nurse_id: str = Field(min_length=3, max_length=90)
    physician_id: str = Field(min_length=3, max_length=90)


class CorrectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original_id: str = Field(pattern=r"^TEST-[a-zA-Z0-9_-]{2,64}$")
    replacement: str = Field(min_length=1, max_length=20)


class VitalsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    measurements: dict[str, str | int | float] = Field(min_length=1, max_length=8)


def _as_http_error(exc: ClinicalWorkflowError) -> HTTPException:
    message = str(exc)
    low = message.lower()
    if "no encontrad" in low or "entre clínicas" in low:
        return HTTPException(404, "Recurso clínico ficticio no encontrado")
    if any(token in low for token in (
        "no autorizado", "no asignad", "no está asignad", "este médico", "este perfil",
        "rol clínico", "perfil no", "no puede", "sin permiso"
    )):
        return HTTPException(403, "No autorizado para esta visita")
    if any(token in low for token in (
        "no está", "primero", "todavía", "inicia", "debe revisar",
        "ya tiene", "tiene una corrección", "preconsulta"
    )):
        return HTTPException(409, message)
    return HTTPException(422, message)


def private(payload: Any, *, status_code: int = 200) -> JSONResponse:
    return JSONResponse(payload, status_code=status_code, headers={
        "Cache-Control": "no-store, max-age=0",
        "Pragma": "no-cache",
        "X-Robots-Tag": "noindex, nofollow, noarchive",
        "Vary": "Cookie",
    })


def attach_health_workflow_api(app, require_login, roster_json: str, *, workflow=None):
    """Mount after confirming local-only preview feature gate."""
    roster = ClinicalDemoRoster(roster_json)
    clinical = workflow if workflow is not None else ClinicalWorkflow()
    records = SyntheticRecordLab()
    encounter_by_visit = {}
    records_lock = threading.RLock()

    def linked_encounter(actor, visit_id):
        clinical.get_visit(actor, visit_id)
        eid = encounter_by_visit.get((actor.clinic_id, visit_id))
        if not eid:
            raise ClinicalWorkflowError('Encuentro no encontrado')
        return eid

    def who(req: Request) -> Actor:
        user = require_login(req)
        return roster.actor(user["id"])

    def guarded(action):
        try:
            return action()
        except ClinicalWorkflowError as exc:
            raise _as_http_error(exc) from None

    @app.get("/api/flowpass-health/demo/session", include_in_schema=False)
    def get_demo_session(req: Request):
        actor = who(req)
        return private({
            "user_id": actor.user_id, "clinic_id": actor.clinic_id,
            "role": actor.role, "team": roster.team(actor),
            "synthetic_only": True,
        })

    @app.get("/api/flowpass-health/demo/visits", include_in_schema=False)
    def get_demo_visits(req: Request):
        actor = who(req)
        return private({"visits": guarded(lambda: clinical.list_visits(actor))})

    @app.post("/api/flowpass-health/demo/visits", include_in_schema=False, status_code=201)
    def new_demo_visit(req: Request, body: AssignVisitInput):
        actor = who(req)
        if actor.role != ROLE_RECEPTION:
            raise HTTPException(403, "Solo recepción registra visitas ficticias")
        roster.verify_staff(actor, body.nurse_id, body.physician_id)
        if len(clinical.list_visits(actor)) >= _MAX_VISITS_PER_CLINIC:
            raise HTTPException(429, "Laboratorio local lleno; reinicia el servidor de pruebas")
        # These refs are ALWAYS generated, never provided by a patient or the UI.
        suffix = secrets.token_hex(6)
        def create_both():
            with records_lock:
                patient_ref="TEST-patient-"+suffix
                ticket_ref="TEST-"+suffix
                # The lab must accept the assignment before creating an
                # encounter. All refs are generated by the server.
                record_id=records.open_encounter(
                    actor, clinic_id=actor.clinic_id, patient_id=patient_ref,
                    ticket_ref=ticket_ref,
                    assignment=StaffAssignment("TEST-"+body.nurse_id,
                                               "TEST-"+body.physician_id),
                )
                created=clinical.register_arrival(
                    actor, patient_ref=patient_ref, ticket_ref=ticket_ref,
                    nurse_id=body.nurse_id, physician_id=body.physician_id,
                )
                encounter_by_visit[(actor.clinic_id,created["visit_id"])]=record_id
                return created
        created=guarded(create_both)
        return private(created,status_code=201)

    @app.get("/api/flowpass-health/demo/visits/{visit_id}", include_in_schema=False)
    def get_demo_visit(req: Request, visit_id: str):
        actor = who(req)
        return private(guarded(lambda: clinical.get_visit(actor, visit_id)))

    @app.post("/api/flowpass-health/demo/visits/{visit_id}/start-triage", include_in_schema=False)
    def start_triage(req: Request, visit_id: str):
        actor = who(req)
        return private({"status": guarded(lambda: clinical.start_triage(actor, visit_id))})

    @app.post("/api/flowpass-health/demo/visits/{visit_id}/complete-triage", include_in_schema=False)
    def complete_triage(req: Request, visit_id: str, body: VitalsInput):
        actor = who(req)
        def complete_both():
            from flowpass_health_core import validate_vitals
            with records_lock:
                eid=linked_encounter(actor,visit_id)
                current=clinical.get_visit(actor,visit_id)
                if current["status"]!="triage":
                    raise ClinicalWorkflowError("La preconsulta no está activa")
                validate_vitals(body.measurements)
                # Same-process synthetic rehearsal: append the immutable
                # measurements first, then move the workflow forward.
                records.add_measurements(
                    Actor(actor.clinic_id,"TEST-"+actor.user_id,actor.role),
                    eid,body.measurements,
                )
                return clinical.complete_triage(actor,visit_id,body.measurements)
        return private({"status":guarded(complete_both)})

    @app.post("/api/flowpass-health/demo/visits/{visit_id}/start-consultation", include_in_schema=False)
    def start_consultation(req: Request, visit_id: str):
        actor = who(req)
        return private({"status": guarded(lambda: clinical.start_consultation(actor, visit_id))})

    @app.post("/api/flowpass-health/demo/visits/{visit_id}/review-vitals", include_in_schema=False)
    def review_vitals(req: Request, visit_id: str):
        actor = who(req)
        return private(guarded(lambda: clinical.review_vitals(actor, visit_id)))

    @app.post("/api/flowpass-health/demo/visits/{visit_id}/prepare-note", include_in_schema=False)
    def prepare_note(req: Request, visit_id: str):
        actor = who(req)
        def prepare_both():
            with records_lock:
                eid=linked_encounter(actor,visit_id)
                draft=clinical.prepare_note_draft(actor,visit_id)
                version=records.create_note_version(
                    Actor(actor.clinic_id,"TEST-"+actor.user_id,actor.role),eid
                )
                draft["vitals"]=version["objective"]
                draft["version"]=version["version"]
                draft["note_version_id"]=version["note_version_id"]
                return draft
        return private(guarded(prepare_both))

    @app.get("/api/flowpass-health/demo/visits/{visit_id}/history", include_in_schema=False)
    def read_history(req: Request, visit_id: str):
        actor=who(req)
        def read():
            with records_lock:
                eid=linked_encounter(actor,visit_id)
                if actor.role not in (ROLE_NURSE, ROLE_PHYSICIAN):
                    raise ClinicalWorkflowError("Perfil no autorizado para historial")
                lab_actor=Actor(actor.clinic_id,"TEST-"+actor.user_id,actor.role)
                observations=records.list_observations(lab_actor,eid)
                versions=(records.list_note_versions(lab_actor,eid)
                          if actor.role==ROLE_PHYSICIAN else [])
                return {"synthetic_only":True,"observations":observations,
                        "note_versions":versions}
        return private(guarded(read))

    @app.post("/api/flowpass-health/demo/visits/{visit_id}/corrections", include_in_schema=False)
    def correct_measurement(req: Request, visit_id: str, body: CorrectionInput):
        actor=who(req)
        def correct():
            with records_lock:
                eid=linked_encounter(actor,visit_id)
                if actor.role!=ROLE_NURSE:
                    raise ClinicalWorkflowError("Perfil no autorizado para correcciones")
                current=clinical.get_visit(actor,visit_id)
                if current["status"] not in ("ready_for_physician","triage"):
                    raise ClinicalWorkflowError("La corrección está restringida a preconsulta")
                lab_actor=Actor(actor.clinic_id,"TEST-"+actor.user_id,actor.role)
                newid=records.correct_measurement(
                    lab_actor,eid,body.original_id,body.replacement)
                return {"observation_id":newid,"synthetic_only":True}
        return private(guarded(correct))

    return clinical
