from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from queue import Queue
from threading import Event
from time import monotonic, sleep

import pytest
from sqlalchemy import select, text

from app.models.agenda import Appointment, Dentist, DentistSite
from app.services import agenda_service


@pytest.mark.parametrize("second_operation", ["create", "reschedule", "adjust-time"])
def test_overlapping_bookings_for_same_patient_different_dentists(
    api_client, db_session, security_world, monkeypatch, second_operation,
):
    clinic = security_world.tenant_a
    dentist = Dentist(
        company_id=clinic.company.id, name="Profesional ficticio alterno",
        status="Activo", created_by=clinic.admin.user.id,
    )
    db_session.add(dentist)
    db_session.flush()
    db_session.add(DentistSite(
        company_id=clinic.company.id, dentist_id=dentist.id,
        site_id=clinic.site_1.id, created_by=clinic.admin.user.id,
    ))
    db_session.commit()

    starts = (datetime.now(timezone.utc) + timedelta(days=3)).replace(
        hour=15, minute=0, second=0, microsecond=0,
    )
    ends = starts + timedelta(minutes=30)
    patient_id = clinic.patient.id
    first_dentist_id = clinic.dentist_profile.id
    second_dentist_id = dentist.id
    base_url = "/api/appointments"
    token = clinic.admin.token
    data = {
        "site_id": str(clinic.site_1.id),
        "dentist_id": str(first_dentist_id),
        "starts_at": starts.isoformat(),
        "ends_at": ends.isoformat(),
        "reason": "Control ficticio",
    }

    def create_payload(payload):
        return {
            **payload, "patient_id": str(patient_id),
            "appointment_type_id": str(clinic.appointment_type.id),
        }

    # Create uses the same slot; moves overlap partially. All use another dentist.
    offset = timedelta(minutes=0 if second_operation == "create" else 15)
    second_data = {
        **data, "dentist_id": str(second_dentist_id),
        "starts_at": (starts + offset).isoformat(),
        "ends_at": (ends + offset).isoformat(),
    }
    if second_operation == "create":
        second_path = base_url
        second_data = create_payload(second_data)
    else:
        original = api_client.post(base_url, token=token, json=create_payload({
            **second_data,
            "starts_at": (starts - timedelta(hours=2)).isoformat(),
            "ends_at": (ends - timedelta(hours=2)).isoformat(),
        }))
        assert original.status_code == 201, original.text
        second_path = f"{base_url}/{original.json()['id']}/{second_operation}"

    first_checked, release_first = Event(), Event()
    second_pid = Queue()
    find_conflicts = agenda_service._find_conflicts
    validate_conflicts = agenda_service._validate_conflicts

    def pause_first_after_read(session, **kwargs):
        result = find_conflicts(session, **kwargs)
        if kwargs["dentist_id"] == first_dentist_id:
            first_checked.set()
            assert release_first.wait(15), "First appointment was not released"
        return result

    def identify_second_transaction(session, context, **kwargs):
        if kwargs["dentist_id"] == second_dentist_id:
            second_pid.put(session.scalar(text("SELECT pg_backend_pid()")))
        return validate_conflicts(session, context, **kwargs)

    monkeypatch.setattr(agenda_service, "_find_conflicts", pause_first_after_read)
    monkeypatch.setattr(agenda_service, "_validate_conflicts", identify_second_transaction)

    first_data = create_payload(data)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(api_client.post, base_url, token=token, json=first_data)
        try:
            assert first_checked.wait(8), "First appointment did not reach the conflict check"
            second = pool.submit(api_client.post, second_path, token=token, json=second_data)
            pid = second_pid.get(timeout=8)
            # Continue only once PostgreSQL confirms the second transaction is
            # waiting, or the unprotected request has already gone through.
            deadline = monotonic() + 8
            while not second.done():
                if db_session.scalar(text("""
                    SELECT EXISTS (
                        SELECT 1 FROM pg_locks
                        WHERE pid = :pid AND locktype = 'advisory' AND NOT granted
                    )
                """), {"pid": pid}):
                    break
                assert monotonic() < deadline, "Second appointment neither waited nor completed"
                sleep(0.01)
        finally:
            release_first.set()

        accepted = first.result(timeout=8)
        conflict = second.result(timeout=8)

    assert accepted.status_code == 201, accepted.text
    assert conflict.status_code == 409, (accepted.status_code, conflict.status_code)
    assert conflict.json()["detail"]["message"] == "El paciente ya tiene una cita en ese horario."
    overlapping = db_session.scalars(select(Appointment).where(
        Appointment.patient_id == patient_id,
        Appointment.status.in_(agenda_service.ACTIVE_CONFLICT_STATES),
        Appointment.is_active.is_(True),
        Appointment.starts_at < ends,
        Appointment.ends_at > starts,
    )).all()
    assert [str(row.id) for row in overlapping] == [accepted.json()["id"]]
