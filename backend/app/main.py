import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import configure_logging
from app.routers.agenda_router import router as agenda_router
from app.routers.auth_router import router as auth_router
from app.routers.clinical_record_router import (
    evolution_router as clinical_evolution_router,
    router as clinical_record_router,
)
from app.routers.clinical_document_router import router as clinical_document_router
from app.routers.clinical_file_router import router as clinical_file_router
from app.routers.consent_template_router import router as consent_template_router
from app.routers.consent_library_router import router as consent_library_router
from app.routers.consent_instance_router import router as consent_instance_router
from app.routers.consent_access_router import private as consent_access_router, public as public_consent_router
from app.routers.health_router import router as health_router
from app.routers.demo_request_router import platform as platform_demo_request_router, public as public_demo_request_router
from app.routers.organization_router import router as organization_router
from app.routers.orthodontics_router import router as orthodontics_router
from app.routers.orthodontic_case_router import router as orthodontic_case_router
from app.routers.orthodontic_evolution_router import router as orthodontic_evolution_router
from app.routers.orthodontic_record_router import router as orthodontic_record_router
from app.routers.followup_router import router as followup_router
from app.routers.odontogram_router import (
    odontogram_router,
    router as patient_odontogram_router,
)
from app.routers.patient_router import router as patient_router
from app.routers.patient_import_router import router as patient_import_router
from app.routers.periodontogram_router import router as periodontogram_router
from app.routers.platform_router import router as platform_router
from app.routers.prescription_router import router as prescription_router
from app.routers.report_router import router as report_router
from app.routers.treatment_router import router as treatment_router
from app.routers.user_router import router as user_router
from app.routers.usage_adoption_router import router as usage_adoption_router
from app.routers.commercial_control_router import router as commercial_control_router


def create_app() -> FastAPI:
    configure_logging()

    maintenance_file = Path(
        os.environ.get("DENTIA_MAINTENANCE_FILE", "/app/storage/.dentia-maintenance")
    )

    app = FastAPI(
        title=settings.app_name,
        debug=settings.app_debug,
    )

    @app.middleware("http")
    async def fail_closed_during_maintenance(request: Request, call_next):
        if request.url.path != "/health" and maintenance_file.is_file():
            return JSONResponse(
                status_code=503,
                content={
                    "detail": {
                        "code": "MAINTENANCE_ACTIVE",
                        "message": "Dentia está temporalmente en mantenimiento.",
                    }
                },
                headers={"Retry-After": "300"},
            )
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def safe_public_consent_validation_error(request: Request, exc: RequestValidationError):
        if request.url.path.startswith("/api/public/appointment-confirmation/"):
            return JSONResponse(
                status_code=422,
                headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
                content={"detail": "Este enlace ya no está disponible."},
            )
        if request.method == "POST" and request.url.path == "/api/public/demo-requests":
            return JSONResponse(
                status_code=422,
                content={
                    "detail": {
                        "code": "DEMO_REQUEST_INVALID",
                        "message": "Revisa los campos obligatorios y la autorización de contacto.",
                    }
                },
            )
        if request.method == "POST" and request.url.path.startswith("/api/public/consents/") and request.url.path.endswith("/acceptance"):
            return JSONResponse(status_code=422,content={"detail":{"code":"REQUEST_INVALID","message":"La solicitud de aceptación está incompleta o no es válida."}})
        return await request_validation_exception_handler(request,exc)

    app.include_router(health_router)
    app.include_router(public_demo_request_router)
    app.include_router(auth_router)
    app.include_router(user_router)
    app.include_router(organization_router)
    app.include_router(orthodontics_router)
    app.include_router(orthodontic_case_router)
    app.include_router(orthodontic_evolution_router)
    app.include_router(orthodontic_record_router)
    app.include_router(agenda_router)
    app.include_router(patient_router)
    app.include_router(patient_import_router)
    app.include_router(periodontogram_router)
    app.include_router(patient_odontogram_router)
    app.include_router(odontogram_router)
    app.include_router(clinical_record_router)
    app.include_router(clinical_evolution_router)
    app.include_router(clinical_document_router)
    app.include_router(clinical_file_router)
    app.include_router(consent_template_router)
    app.include_router(consent_library_router)
    app.include_router(consent_instance_router)
    app.include_router(consent_access_router)
    app.include_router(public_consent_router)
    app.include_router(prescription_router)
    app.include_router(followup_router)
    app.include_router(platform_router)
    app.include_router(platform_demo_request_router)
    app.include_router(usage_adoption_router)
    app.include_router(commercial_control_router)
    app.include_router(report_router)
    app.include_router(treatment_router)

    return app


app = create_app()
