"""Shared pytest fixtures.

Environment variables are set before the application is imported so that the
suite never depends on a developer's `.env` file and never points at a real
database.
"""

from __future__ import annotations

import os

os.environ["APP_ENV"] = "test"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://synaptix:synaptix@127.0.0.1:5432/synaptix_test"
os.environ["REDIS_URL"] = "redis://127.0.0.1:6379/15"
os.environ["S3_ENDPOINT_URL"] = "http://127.0.0.1:9000"
os.environ["S3_BUCKET_NAME"] = "synaptix-test"

import httpx  # import order is deliberate: env vars must land first
import pytest

from app.main import create_app


@pytest.fixture()
def app():  # type: ignore[no-untyped-def]
    """Fresh application instance per test (avoids shared mutable state)."""
    return create_app()


@pytest.fixture()
async def client(app):  # type: ignore[no-untyped-def]
    """HTTP client bound to the ASGI app; no network socket is opened."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
