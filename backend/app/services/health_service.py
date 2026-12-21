"""Dependency readiness probes.

Each probe is bounded by `HEALTH_CHECK_TIMEOUT_SECONDS` and converts any failure
into a `down` state, so a readiness call can never hang the container orchestrator
or leak driver exceptions into an HTTP response.
"""

from __future__ import annotations

import asyncio
from typing import Literal
from urllib.parse import urlsplit

import redis.asyncio as redis_async
from minio import Minio
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import get_engine
from app.schemas.common import ReadinessResponse, StorageHealthResponse
from app.services.storage_service import StorageService

DependencyState = Literal["up", "down"]


async def _check_database(settings: Settings) -> DependencyState:
    async def probe() -> None:
        engine = get_engine(settings)
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(probe(), timeout=settings.health_check_timeout_seconds)
    except Exception:  # any failure means the dependency is down
        return "down"
    return "up"


async def _check_redis(settings: Settings) -> DependencyState:
    client = redis_async.from_url(
        settings.redis_url,
        socket_connect_timeout=settings.health_check_timeout_seconds,
        socket_timeout=settings.health_check_timeout_seconds,
    )
    try:
        await asyncio.wait_for(client.ping(), timeout=settings.health_check_timeout_seconds)
    except Exception:  # any failure means the dependency is down
        return "down"
    finally:
        await client.aclose()
    return "up"


def _minio_client(settings: Settings) -> Minio:
    endpoint = urlsplit(settings.s3_endpoint_url)
    netloc = endpoint.netloc or endpoint.path
    if not netloc:
        raise ValueError("S3_ENDPOINT_URL must include a host")
    return Minio(
        netloc,
        access_key=settings.s3_access_key_id,
        secret_key=settings.s3_secret_access_key,
        secure=settings.s3_use_ssl or endpoint.scheme == "https",
        region=settings.s3_region,
    )


async def _check_object_storage(settings: Settings) -> DependencyState:
    try:
        res = await asyncio.wait_for(
            StorageService(settings).health_check(),
            timeout=settings.health_check_timeout_seconds,
        )
        return "up" if (res.initialized and res.accessible and res.rw_check) else "down"
    except Exception:  # any failure means the dependency is down
        return "down"


async def build_storage_health_report(settings: Settings) -> StorageHealthResponse:
    """Safely report storage backend diagnostics without secrets or local filesystem paths."""
    res = await StorageService(settings).health_check()
    healthy = res.initialized and res.accessible and res.rw_check
    return StorageHealthResponse(
        status="healthy" if healthy else "unavailable",
        backend=res.backend,
        initialized=res.initialized,
        accessible=res.accessible,
        rw_check=res.rw_check,
        detail=res.detail,
    )


async def build_readiness_report(settings: Settings) -> ReadinessResponse:
    """Probe every required dependency concurrently and summarise the result."""
    database, cache, storage = await asyncio.gather(
        _check_database(settings),
        _check_redis(settings),
        _check_object_storage(settings),
    )

    checks: dict[str, str] = {
        "database": database,
        "redis": cache,
        "object_storage": storage,
    }
    degraded = [name for name, state in checks.items() if state != "up"]

    return ReadinessResponse(
        status="ready" if not degraded else "degraded",
        checks=checks,
        degraded=degraded,
    )
