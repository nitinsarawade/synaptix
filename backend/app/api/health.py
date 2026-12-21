"""System health endpoints.

Paths follow the approved specifications:
  GET /health       — service identity (DOC-04 endpoint catalogue)
  GET /health/live  — liveness probe (DOC-09 §8)
  GET /health/ready — dependency readiness probe (DOC-09 §8)

Routers stay thin: all dependency probing lives in `app.services.health_service`
(DOC-04 §3 module boundary rule 1).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.schemas.common import (
    HealthStatusResponse,
    LivenessResponse,
    ReadinessResponse,
    StorageHealthResponse,
)
from app.services.health_service import build_readiness_report, build_storage_health_report

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthStatusResponse, summary="Service identity")
async def health(settings: Settings = Depends(get_settings)) -> HealthStatusResponse:
    """Return the gateway identity without touching any dependency."""
    return HealthStatusResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get("/health/live", response_model=LivenessResponse, summary="Liveness probe")
async def liveness() -> LivenessResponse:
    """Report that the web process is responsive."""
    return LivenessResponse(status="alive")


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    responses={503: {"model": ReadinessResponse, "description": "A dependency is unavailable"}},
)
async def readiness(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> ReadinessResponse:
    """Check PostgreSQL, Redis and object storage connectivity."""
    report = await build_readiness_report(settings)
    if report.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report


@router.get(
    "/health/storage",
    response_model=StorageHealthResponse,
    summary="Storage backend diagnostics",
    responses={503: {"model": StorageHealthResponse, "description": "Storage unavailable"}},
)
async def storage_health(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> StorageHealthResponse:
    """Safely report storage backend selection and read/write verification."""
    report = await build_storage_health_report(settings)
    if report.status != "healthy":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report
