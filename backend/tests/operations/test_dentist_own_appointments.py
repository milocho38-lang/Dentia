from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select

from app.models.agenda import Appointment, Dentist, DentistSite
from app.models.audit_event import AuditEvent


def test_dentist_schedules_own_appointment_without_gaining_admin_permissions(
    api_client, db_session, security_world,
):
    clinic = security_world.tenant_a
    other = security_world.tenant_b
    actor = clinic.dentist
    linked = Dentist(
        company_id=clinic.company.id, user_id=actor.user.id, name="Odontólogo propio",
        status="Activo", created_by=clinic.admin.user.id,
    )
    db_session.add(linked)
    db_session.flush()
    for site in (clinic.site_1, clinic.site_2):
        db_session.add(DentistSite(
            company_id=clinic.company.id, dentist_id=linked.id, site_id=site.id,
            created_by=clinic.admin.user.id,
        ))
    db_session.commit()
    options = api_client.get("/api/agenda/options", token=actor.token).json()
    assert options["own_dentist_id"] == str(linked.id)
    assert {row["id"] for row in options["sites"]} == {str(clinic.site_1.id)}
    assert any(row["id"] == str(clinic.dentist_profile.id) for row in options["dentists"])

    starts = (datetime.now(timezone.utc) + timedelta(days=3)).replace(
        hour=15, minute=0, second=0, microsecond=0,
    )
    payload = {
        "patient_id": str(clinic.patient.id), "dentist_id": str(linked.id),
        "site_id": str(clinic.site_1.id), "appointment_type_id": str(clinic.appointment_type.id),
        "starts_at": starts.isoformat(), "ends_at": (starts + timedelta(minutes=30)).isoformat(),
        "reason": "Control de ortodoncia ficticio",
    }
    path = "/api/appointments"

    def post(**fields):
        return api_client.post(path, token=actor.token, json={**payload, **fields})

    assert post(dentist_id=str(clinic.dentist_profile.id)).status_code == 403
    assert post(site_id=str(clinic.site_2.id)).status_code == 403
    assert post(patient_id=str(other.patient.id)).status_code == 400
    assert post(is_overbook=True, overbook_reason="No permitido").status_code == 403
    assert api_client.post(path, json=payload).status_code == 401

    created = post()
    assert created.status_code == 201, created.text
    appointment_id = UUID(created.json()["id"])
    assert created.json()["status"] == "Programada"
    assert db_session.get(Appointment, appointment_id).created_by == actor.user.id
    audit = db_session.scalar(select(AuditEvent).where(
        AuditEvent.action == "APPOINTMENT_CREATED", AuditEvent.entity_id == appointment_id,
    ))
    assert audit.user_id == actor.user.id

    conflict = post()
    assert conflict.status_code == 409, conflict.text
    assert conflict.json()["detail"]["conflicts"] == []
    assert conflict.json()["detail"]["can_overbook"] is False
    assert api_client.post(f"{path}/{appointment_id}/cancel", token=actor.token, json={
        "reason": "No se amplió el permiso",
    }).status_code == 403

    office = api_client.post(path, token=clinic.secretary.token, json={
        **payload, "dentist_id": str(clinic.dentist_profile.id),
        "starts_at": (starts + timedelta(hours=1)).isoformat(),
        "ends_at": (starts + timedelta(hours=1, minutes=30)).isoformat(),
    })
    assert office.status_code == 201, office.text

    linked.is_active = False
    db_session.commit()
    assert api_client.get("/api/agenda/options", token=actor.token).json()["own_dentist_id"] is None
    assert post().status_code != 201
