from datetime import timedelta

from app.models.agenda import Appointment
from tests.operations.test_appointment_confirmation import PUBLIC, future_appointment, issue

EVENTS = "/api/agenda/events"
CHANGES = f"{EVENTS}/changes"


def test_only_changed_appointment_is_returned_after_patient_confirms(
    api_client, db_session, security_world,
):
    clinic = security_world.tenant_a
    other = security_world.tenant_b
    starts = future_appointment(db_session, clinic)
    future_appointment(db_session, other)
    params = {
        "starts_at": starts.isoformat(),
        "ends_at": (starts + timedelta(hours=2)).isoformat(),
    }
    extra = Appointment(
        company_id=clinic.company.id, patient_id=clinic.patient.id,
        dentist_id=clinic.dentist_profile.id, site_id=clinic.site_1.id,
        appointment_type_id=clinic.appointment_type.id,
        starts_at=starts + timedelta(hours=1), ends_at=starts + timedelta(minutes=90),
        reason="Cita ficticia adicional", status="Programada",
        created_by=clinic.admin.user.id, updated_by=clinic.admin.user.id,
    )
    db_session.add(extra)
    db_session.commit()
    primary_id = str(clinic.appointment.id)
    extra_id = str(extra.id)

    def snapshot():
        response = api_client.get(EVENTS, token=clinic.admin.token, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    def delta(versions):
        response = api_client.post(CHANGES, token=clinic.admin.token, params=params,
                                   json={"versions": versions})
        assert response.status_code == 200, response.text
        assert response.headers["Cache-Control"] == "no-store"
        return response.json()

    before = snapshot()
    assert [item["id"] for item in before["items"]] == [primary_id, extra_id]
    assert set(before["versions"]) == {primary_id, extra_id}
    empty = {"items": [], "versions": {}, "removed_ids": []}
    assert delta(before["versions"]) == empty
    token, _ = issue(api_client, clinic)
    assert delta(before["versions"]) == empty  # generating the link changes no rendered data
    assert api_client.post(f"{PUBLIC}/confirm", json={"token": token}).status_code == 200

    change = delta(before["versions"])
    assert change["removed_ids"] == []
    assert [item["id"] for item in change["items"]] == [primary_id]
    assert change["items"][0]["status"] == "Confirmada"
    assert change["items"][0]["confirmation_method"] == "Enlace paciente"
    assert change["items"][0]["confirmed_at"]
    assert change["versions"][primary_id] != before["versions"][primary_id]
    after = snapshot()
    versions = {**before["versions"], **change["versions"]}
    assert versions == after["versions"]
    assert change["items"][0] == after["items"][0]
    assert delta(versions) == empty

    # Other rendered data, newly visible appointments and moves out of range
    # must continue to appear as with the original full refresh.
    db_session.refresh(extra)
    extra.starts_at += timedelta(days=1)
    extra.ends_at += timedelta(days=1)
    clinic.patient.mobile = "12025550101"
    clinic.evolution.version += 1
    db_session.commit()
    moved = delta(versions)
    assert moved["removed_ids"] == [extra_id]
    assert [item["id"] for item in moved["items"]] == [primary_id]
    assert moved["items"][0]["patient_mobile"] == "12025550101"
    assert moved["items"][0]["clinical_evolution_version"] == clinic.evolution.version
    stable = snapshot()
    assert delta(stable["versions"]) == empty
    extra.starts_at -= timedelta(days=1)
    extra.ends_at -= timedelta(days=1)
    db_session.commit()
    reappeared = delta(stable["versions"])
    assert [item["id"] for item in reappeared["items"]] == [extra_id]


def test_incremental_agenda_keeps_access_and_validates_client_snapshot(
    api_client, db_session, security_world,
):
    clinic = security_world.tenant_a
    other = security_world.tenant_b
    starts = future_appointment(db_session, clinic)
    future_appointment(db_session, other)
    params = {"starts_at": starts.isoformat(), "ends_at": (starts + timedelta(hours=2)).isoformat()}
    body = {"versions": {str(clinic.appointment.id): "b" * 32}}
    assert api_client.post(CHANGES, params=params, json=body).status_code == 401
    disallowed = api_client.post(CHANGES, token=clinic.secretary.token,
                                params={**params, "site_id": str(other.site_1.id)}, json=body)
    assert disallowed.status_code == 403
    foreign = api_client.post(CHANGES, token=other.admin.token, params=params, json=body)
    assert foreign.status_code == 200
    assert [row["id"] for row in foreign.json()["items"]] == [str(other.appointment.id)]
    assert str(clinic.appointment.id) not in foreign.json()["versions"]
    assert api_client.post(CHANGES, token=clinic.admin.token, params=params,
                           json={"versions": {str(clinic.appointment.id): "invalid"}}).status_code == 422
