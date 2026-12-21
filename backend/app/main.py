"""FastAPI application entry point with security headers, CORS & startup checks."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, v1
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.core.security_middleware import SecurityHeadersMiddleware
from app.db.session import dispose_engine, ensure_local_sqlite_schema
from app.services.storage_service import StorageService

logger = get_logger(__name__)


def _validate_startup_config(settings: Settings) -> None:
    """Validate critical configuration without ever logging secrets."""
    if not settings.is_local and "change-me" in settings.local_auth_secret:
        raise RuntimeError(
            "Unsafe default local_auth_secret cannot be used in staging/production."
        )
    if not settings.is_local and settings.database_url.startswith("sqlite"):
        raise RuntimeError("SQLite database is only supported in local/test environments.")
    if not settings.is_local:
        if settings.storage_backend == "local" or settings.enable_local_storage_fallback:
            raise RuntimeError(
                "Ephemeral local filesystem storage is prohibited in staging/production. "
                "Set ENABLE_LOCAL_STORAGE_FALLBACK=false and configure private S3 storage."
            )
        if not settings.has_external_s3_config:
            raise RuntimeError(
                "Persistent private S3/MinIO object storage is required in staging/production. "
                "Configure S3_ENDPOINT_URL, S3_BUCKET_NAME, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY."
            )
    logger.info(
        "provider_availability",
        auth0_configured=settings.has_auth0,
        openai_configured=settings.has_openai_key,
        gemini_configured=settings.has_gemini_key,
        cohere_configured=settings.has_cohere_key,
        storage_backend=settings.resolved_storage_backend,
        max_upload_mb=settings.max_upload_bytes // (1024 * 1024),
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Log startup/shutdown cleanly and manage pooled resources."""
    settings: Settings = app.state.settings
    logger.info(
        "application_startup",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )
    _validate_startup_config(settings)
    await ensure_local_sqlite_schema(settings)
    storage_status = await StorageService(settings).ensure_initialized()
    logger.info(
        "storage_initialized",
        backend=storage_status.backend,
        accessible=storage_status.accessible,
        rw_check=storage_status.rw_check,
    )
    try:
        yield
    finally:
        await dispose_engine()
        logger.info("application_shutdown", service=settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application from explicit settings."""
    resolved = settings or get_settings()
    configure_logging(resolved.log_level)

    application = FastAPI(
        title="Synaptix API",
        summary="Document intelligence workspace gateway",
        version=resolved.app_version,
        docs_url="/docs" if resolved.is_local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if resolved.is_local else None,
        lifespan=lifespan,
    )
    application.state.settings = resolved

    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )

    application.include_router(health.router)
    application.include_router(v1.router)
    return application


app = create_app()
