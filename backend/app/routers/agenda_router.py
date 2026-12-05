from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.auth_dependencies import get_request_metadata, require_any_permission, require_permission
from app.database.session import get_db
from app.schemas.agenda_schema import (
    AgendaChangesRequest,
    AgendaChangesResponse,
    AgendaEventsResponse,
    AgendaOptionsResponse,
    AppointmentClinicalContextResponse,
    AppointmentCancelRequest,
    AppointmentConfirmRequest,
    AppointmentCreateRequest,
    AppointmentResponse,
    AppointmentRescheduleRequest,
    AppointmentTimeAdjustRequest,
    AppointmentUpdateRequest,
    AppointmentWhatsAppLinkResponse,
    PublicAppointmentConfirmationRequest,
    PublicAppointmentConfirmationResponse,
    ClinicalCareCompletionRequest,
    ClinicalCareCompletionResponse,
)
from app.services.agenda_service import (
    AgendaError,
    adjust_appointment_time,
    appointment_whatsapp_link,
    cancel_appointment,
    complete_clinical_care,
    confirm_appointment,
    create_appointment,
    get_appointment_clinical_context,
    get_event_changes,
    get_events,
    get_options,
    public_appointment_confirmation,
    reschedule_appointment,
    update_appointment,
)
from app.services.auth_service import AuthContext


router = APIRouter(tags=["Agenda"])


def handle_agenda_error(exc: AgendaError) -> HTTPException:
    if exc.conflicts is not None:
        return HTTPException(
            status_code=exc.status_code,
            detail={
                "message": str(exc),
                "conflicts": [
                    conflict.model_dump(mode="json")
                    for conflict in exc.conflicts
                ],
                "can_overbook": exc.can_overbook,
            },
        )
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/api/agenda/events", response_model=AgendaEventsResponse)
def agenda_events_endpoint(
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.view"))
    ],
    starts_at: datetime = Query(),
    ends_at: datetime = Query(),
    dentist_id: UUID | None = None,
    site_id: UUID | None = None,
) -> AgendaEventsResponse:
    try:
        return get_events(
            session,
            context,
            starts_at=starts_at,
            ends_at=ends_at,
            dentist_id=dentist_id,
            site_id=site_id,
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.post("/api/agenda/events/changes", response_model=AgendaChangesResponse)
def agenda_event_changes_endpoint(
    payload: AgendaChangesRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[AuthContext, Depends(require_permission("appointments.view"))],
    starts_at: datetime = Query(),
    ends_at: datetime = Query(),
    dentist_id: UUID | None = None,
    site_id: UUID | None = None,
) -> AgendaChangesResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return get_event_changes(
            session, context, starts_at=starts_at, ends_at=ends_at,
            dentist_id=dentist_id, site_id=site_id, versions=payload.versions,
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.post(
    "/api/appointments/{appointment_id}/whatsapp-link",
    response_model=AppointmentWhatsAppLinkResponse,
)
def appointment_whatsapp_endpoint(
    appointment_id: UUID,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.update"))
    ],
) -> AppointmentWhatsAppLinkResponse:
    try:
        return appointment_whatsapp_link(
            session,
            context,
            appointment_id,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.get(
    "/api/appointments/{appointment_id}/clinical-context",
    response_model=AppointmentClinicalContextResponse,
)
def appointment_clinical_context_endpoint(
    appointment_id: UUID,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.view"))
    ],
) -> AppointmentClinicalContextResponse:
    try:
        return get_appointment_clinical_context(
            session,
            context,
            appointment_id,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.post(
    "/api/appointments/{appointment_id}/complete-clinical-care",
    response_model=ClinicalCareCompletionResponse,
)
def complete_clinical_care_endpoint(
    appointment_id: UUID,
    payload: ClinicalCareCompletionRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.complete"))
    ],
) -> ClinicalCareCompletionResponse:
    try:
        return complete_clinical_care(
            session,
            context,
            appointment_id,
            payload,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.get("/api/agenda/options", response_model=AgendaOptionsResponse)
def agenda_options_endpoint(
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.view"))
    ],
) -> AgendaOptionsResponse:
    return get_options(session, context)


@router.post(
    "/api/appointments",
    response_model=AppointmentResponse,
    status_code=201,
)
def create_appointment_endpoint(
    payload: AppointmentCreateRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_any_permission("appointments.create", "appointments.create_own"))
    ],
) -> AppointmentResponse:
    try:
        return create_appointment(
            session, context, payload, get_request_metadata(request)
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.patch(
    "/api/appointments/{appointment_id}",
    response_model=AppointmentResponse,
)
def update_appointment_endpoint(
    appointment_id: UUID,
    payload: AppointmentUpdateRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.update"))
    ],
) -> AppointmentResponse:
    try:
        return update_appointment(
            session,
            context,
            appointment_id,
            payload,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.post(
    "/api/appointments/{appointment_id}/confirm",
    response_model=AppointmentResponse,
)
def confirm_appointment_endpoint(
    appointment_id: UUID,
    payload: AppointmentConfirmRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.update"))
    ],
) -> AppointmentResponse:
    try:
        return confirm_appointment(
            session,
            context,
            appointment_id,
            payload.method,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.post(
    "/api/appointments/{appointment_id}/cancel",
    response_model=AppointmentResponse,
)
def cancel_appointment_endpoint(
    appointment_id: UUID,
    payload: AppointmentCancelRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.cancel"))
    ],
) -> AppointmentResponse:
    try:
        return cancel_appointment(
            session,
            context,
            appointment_id,
            payload.reason,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.post(
    "/api/appointments/{appointment_id}/adjust-time",
    response_model=AppointmentResponse,
)
def adjust_appointment_time_endpoint(
    appointment_id: UUID,
    payload: AppointmentTimeAdjustRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.update"))
    ],
) -> AppointmentResponse:
    try:
        return adjust_appointment_time(
            session,
            context,
            appointment_id,
            payload,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


@router.post(
    "/api/appointments/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
)
def reschedule_appointment_endpoint(
    appointment_id: UUID,
    payload: AppointmentRescheduleRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    context: Annotated[
        AuthContext, Depends(require_permission("appointments.update"))
    ],
) -> AppointmentResponse:
    try:
        return reschedule_appointment(
            session,
            context,
            appointment_id,
            payload,
            get_request_metadata(request),
        )
    except AgendaError as exc:
        raise handle_agenda_error(exc)


def _patient_confirmation_response(
    session: Session, token: str, response: Response, *, confirm: bool
) -> PublicAppointmentConfirmationResponse:
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    try:
        result = public_appointment_confirmation(session, token, confirm=confirm)
    except AgendaError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc), headers=headers) from exc
    response.headers.update(headers)
    return result


@router.post("/api/public/appointment-confirmation/details", response_model=PublicAppointmentConfirmationResponse)
def public_confirmation_details_endpoint(
    payload: PublicAppointmentConfirmationRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
) -> PublicAppointmentConfirmationResponse:
    return _patient_confirmation_response(session, payload.token, response, confirm=False)


@router.post("/api/public/appointment-confirmation/confirm", response_model=PublicAppointmentConfirmationResponse)
def public_confirmation_submit_endpoint(
    payload: PublicAppointmentConfirmationRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
) -> PublicAppointmentConfirmationResponse:
    return _patient_confirmation_response(session, payload.token, response, confirm=True)
