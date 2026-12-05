from datetime import timedelta

from sqlalchemy import event

from app.models.agenda import Appointment, Patient


def test_agenda_event_query_count_is_constant_and_preserves_clinical_flags(
    api_client, db_session, security_world,
):
    clinic = security_world.tenant_a
    start = clinic.appointment.starts_at
    patient_without_record = Patient(
        company_id=clinic.company.id, first_names="Paciente", last_names="Ficticio",
        mobile="12025550143", status="Activo", search_text="paciente ficticio",
        created_by=clinic.admin.user.id, updated_by=clinic.admin.user.id,
    )
    db_session.add(patient_without_record)
    db_session.flush()

    extra = []
    for slot in range(1, 40):
        starts_at = start + timedelta(minutes=30 * slot)
        row = Appointment(
            company_id=clinic.company.id,
            patient_id=clinic.patient.id if slot % 2 else patient_without_record.id,
            dentist_id=clinic.dentist_profile.id,
            site_id=clinic.site_1.id,
            appointment_type_id=clinic.appointment_type.id,
            starts_at=starts_at, ends_at=starts_at + timedelta(minutes=30),
            reason="Control ficticio", status="Confirmada" if slot == 1 else "Programada",
            created_by=clinic.admin.user.id, updated_by=clinic.admin.user.id,
        )
        db_session.add(row)
        extra.append(row)
    db_session.commit()

    def read_events(until):
        count = 0

        def before_cursor_execute(*_):
            nonlocal count
            count += 1

        connector = db_session.get_bind()
        event.listen(connector, "before_cursor_execute", before_cursor_execute)
        try:
            response = api_client.get("/api/agenda/events", token=clinic.admin.token, params={
                "starts_at": start.isoformat(), "ends_at": until.isoformat(),
            })
        finally:
            event.remove(connector, "before_cursor_execute", before_cursor_execute)
        assert response.status_code == 200, response.text
        return response.json()["items"], count

    single, single_count = read_events(start + timedelta(minutes=30))
    full, full_count = read_events(start + timedelta(hours=20))
    print(f"Agenda SQL statements: 1 event={single_count}; 40 events={full_count}")

    first, with_record, without_record, *_ = full
    assert single == [first]
    assert [item["id"] for item in full] == [
        str(clinic.appointment.id), *(str(row.id) for row in extra),
    ]
    assert first["clinical_record_exists"] is True
    assert first["clinical_evolution_id"] == str(clinic.evolution.id)
    assert first["clinical_evolution_status"] == clinic.evolution.status
    assert first["clinical_evolution_version"] == clinic.evolution.version
    assert with_record["clinical_record_exists"] is True
    assert with_record["status"] == "Confirmada"
    assert without_record["clinical_record_exists"] is False
    for item in full[1:]:
        assert item["clinical_evolution_id"] is None
        assert item["clinical_evolution_status"] is None
        assert item["clinical_evolution_version"] is None
    assert full_count == single_count, "Agenda must not run extra SQL per appointment"
