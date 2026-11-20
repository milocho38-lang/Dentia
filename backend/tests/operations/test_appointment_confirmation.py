from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from app.models.agenda import Appointment, AppointmentHistory
from app.models.audit_event import AuditEvent

PUBLIC = "/api/public/appointment-confirmation"


def future_appointment(db_session, tenant):
    starts = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
        hour=18, minute=30, second=0, microsecond=0
    )
    tenant.appointment.starts_at = starts
    tenant.appointment.ends_at = starts + timedelta(minutes=30)
    tenant.appointment.status = "Programada"
    db_session.commit()
    return starts


def issue(api_client, tenant):
    response = api_client.post(
        f"/api/appointments/{tenant.appointment.id}/whatsapp-link", token=tenant.admin.token
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["includes_confirmation_link"] is True
    assert "%F0%9F%A6%B7" in result["url"]
    assert "%EF%BF%BD" not in result["url"]
    share_url = urlsplit(result["url"])
    assert (share_url.scheme, share_url.netloc, share_url.path) == (
        "https", "api.whatsapp.com", "/send/",
    )
    decoded = parse_qs(share_url.query, encoding="utf-8", errors="strict")
    assert decoded["phone"] == [result["phone"]]
    assert decoded["text"] == [result["message"]]
    assert "\ufffd" not in result["message"]
    link = result["message"].split("Confirma tu asistencia aquí: ")[1].splitlines()[0]
    parts = urlsplit(link)
    assert parts.path == "/confirmar-cita"
    assert not parts.query
    assert len(parts.fragment) == 43
    return parts.fragment, result["message"]


def test_public_appointment_confirmation_is_minimal_and_idempotent(
    api_client, db_session, security_world
):
    tenant = security_world.tenant_a
    other = security_world.tenant_b
    started = future_appointment(db_session, tenant)
    future_appointment(db_session, other)
    path = f"/api/appointments/{tenant.appointment.id}/whatsapp-link"
    assert api_client.post(path).status_code == 401
    assert api_client.post(path, token=other.admin.token).status_code == 404
    assert api_client.post(path, token=tenant.inactive_membership_user.token).status_code in {401, 403}
    profile = f"/api/dentists/{tenant.dentist_profile.id}/professional-profile"
    name = tenant.dentist_profile.name
    assert api_client.patch(profile, token=other.admin.token, json={"name": name, "reminder_title": "Dra."}).status_code == 404
    assert api_client.patch(profile, token=tenant.secretary.token, json={"name": name, "reminder_title": "Dra."}).status_code == 403
    updated = api_client.patch(profile, token=tenant.admin.token, json={"name": name, "reminder_title": "Dra."})
    assert updated.status_code == 200, updated.text
    assert updated.json()["reminder_title"] == "Dra."
    assert api_client.patch(profile, token=tenant.admin.token, json={"name": name}).json()["reminder_title"] == "Dra."
    token, message = issue(api_client, tenant)
    assert message.count("🦷") == 1
    assert f"con la Dra. {name.removeprefix('Dra. ')}" in message
    assert "13:30" in message
    preview = api_client.post(f"{PUBLIC}/details", json={"token": token})
    assert preview.status_code == 200, preview.text
    assert preview.headers["Cache-Control"] == "no-store"
    assert preview.json() == {"date": started.strftime("%d/%m/%Y"), "time": "13:30", "confirmed": False}
    db_session.refresh(tenant.appointment)
    assert tenant.appointment.status == "Programada"
    assert tenant.appointment.confirmation_token_hash != token
    audit = db_session.scalar(select(AuditEvent).where(AuditEvent.action == "APPOINTMENT_WHATSAPP_LINK_GENERATED"))
    assert audit.detail == {"includes_confirmation_link": True}
    assert api_client.post(f"{PUBLIC}/confirm", json={"token": "z" * 43}).status_code == 404
    invalid = api_client.post(f"{PUBLIC}/confirm", json={"token": "invalid-secret"})
    assert invalid.status_code == 422
    assert invalid.headers["Cache-Control"] == "no-store"
    assert "invalid-secret" not in invalid.text
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: api_client.post(f"{PUBLIC}/confirm", json={"token": token}), range(2)))
    assert all(result.status_code == 200 and result.json()["confirmed"] is True for result in results), [result.text for result in results]
    db_session.refresh(tenant.appointment)
    db_session.refresh(other.appointment)
    assert tenant.appointment.status == "Confirmada"
    assert tenant.appointment.confirmed_at is not None
    assert tenant.appointment.confirmed_by is None
    assert tenant.appointment.confirmation_method == "Enlace paciente"
    assert other.appointment.status == "Programada"
    assert len(db_session.scalars(select(AppointmentHistory).where(
        AppointmentHistory.appointment_id == tenant.appointment.id,
        AppointmentHistory.new_status == "Confirmada",
    )).all()) == 1
    assert len(db_session.scalars(select(AuditEvent).where(AuditEvent.action == "APPOINTMENT_CONFIRMED")).all()) == 1


@pytest.mark.parametrize("change", ["expire", "regenerate", "cancel", "reschedule", "adjust-time"])
def test_stale_public_link_cannot_confirm(change, api_client, db_session, security_world):
    tenant = security_world.tenant_a
    started = future_appointment(db_session, tenant)
    token, message = issue(api_client, tenant)
    assert f"con {tenant.dentist_profile.name.removeprefix('Dra. ')} en" in message
    path = f"/api/appointments/{tenant.appointment.id}"
    new_id = None
    if change == "expire":
        db_session.refresh(tenant.appointment)
        tenant.appointment.confirmation_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db_session.commit()
    elif change == "regenerate":
        fresh, _ = issue(api_client, tenant)
        assert fresh != token
        assert api_client.post(f"{PUBLIC}/details", json={"token": fresh}).status_code == 200
    else:
        payload = {"reason": "Cambio solicitado"}
        if change != "cancel":
            payload.update(
                dentist_id=str(tenant.dentist_profile.id),
                site_id=str(tenant.site_1.id),
                starts_at=(started + timedelta(days=1)).isoformat(),
                ends_at=(started + timedelta(days=1, minutes=30)).isoformat(),
            )
        modified = api_client.post(f"{path}/{change}", token=tenant.admin.token, json=payload)
        assert modified.status_code == 200, modified.text
        if change == "reschedule":
            new_id = modified.json()["id"]
    for action in ("details", "confirm"):
        assert api_client.post(f"{PUBLIC}/{action}", json={"token": token}).status_code == 404
    db_session.refresh(tenant.appointment)
    assert tenant.appointment.status != "Confirmada"
    if new_id:
        assert db_session.get(Appointment, new_id).status == "Programada"


def test_confirmation_uses_site_time_and_preserves_manual_workflow(
    api_client, db_session, security_world
):
    from zoneinfo import ZoneInfo

    tenant = security_world.tenant_a
    started = future_appointment(db_session, tenant)
    tenant.site_1.timezone = "America/Santiago"
    tenant.dentist_profile.reminder_title = "Dr."
    db_session.commit()
    token, message = issue(api_client, tenant)
    local = started.astimezone(ZoneInfo("America/Santiago"))
    assert f"con el Dr. {tenant.dentist_profile.name.removeprefix('Dra. ')}" in message
    assert local.strftime("%H:%M") in message
    appointment_path = f"/api/appointments/{tenant.appointment.id}"
    manual = api_client.post(
        f"{appointment_path}/confirm", token=tenant.admin.token, json={"method": "Llamada"}
    )
    assert manual.status_code == 200, manual.text
    assert manual.json()["confirmation_method"] == "Llamada"
    receipt = api_client.post(f"{PUBLIC}/confirm", json={"token": token})
    assert receipt.status_code == 200 and receipt.json()["confirmed"]
    assert receipt.json()["time"] == local.strftime("%H:%M")
    db_session.refresh(tenant.appointment)
    assert tenant.appointment.confirmed_by == tenant.admin.user.id
    assert tenant.appointment.confirmation_method == "Llamada"
    reminder = api_client.post(f"{appointment_path}/whatsapp-link", token=tenant.admin.token)
    assert reminder.status_code == 200, reminder.text
    assert reminder.json()["includes_confirmation_link"] is False


def test_cancellation_cannot_be_overwritten_by_simultaneous_confirmation(
    api_client, db_session, security_world
):
    tenant = security_world.tenant_a
    future_appointment(db_session, tenant)
    token, _ = issue(api_client, tenant)
    with ThreadPoolExecutor(max_workers=2) as pool:
        confirm = pool.submit(api_client.post, f"{PUBLIC}/confirm", json={"token": token})
        cancel = pool.submit(
            api_client.post,
            f"/api/appointments/{tenant.appointment.id}/cancel",
            token=tenant.admin.token,
            json={"reason": "Cancelación de prueba"},
        )
        assert cancel.result().status_code == 200
        assert confirm.result().status_code in {200, 404}
    db_session.refresh(tenant.appointment)
    assert tenant.appointment.status == "Cancelada"
    assert api_client.post(f"{PUBLIC}/confirm", json={"token": token}).status_code == 404
