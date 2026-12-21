"""Health endpoint contract tests."""

from __future__ import annotations

import httpx


async def test_health_reports_service_identity(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "status": "ok",
        "service": "synaptix-api",
        "version": "0.1.0",
        "environment": "test",
    }


async def test_liveness_does_not_require_dependencies(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


async def test_liveness_is_exposed_without_api_version_prefix(
    client: httpx.AsyncClient,
) -> None:
    # DOC-09 §8 fixes the probe paths; a future /api/v1 mount must not move them.
    assert (await client.get("/api/v1/health/live")).status_code == 404
