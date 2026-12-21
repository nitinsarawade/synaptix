"""Shared API schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthStatusResponse(BaseModel):
    """`GET /health` payload (DOC-04 endpoint catalogue)."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str


class LivenessResponse(BaseModel):
    """`GET /health/live` payload (DOC-09 §8)."""

    status: Literal["alive"] = "alive"


class ReadinessResponse(BaseModel):
    """`GET /health/ready` payload (DOC-09 §8)."""

    status: Literal["ready", "degraded"]
    checks: dict[str, str] = Field(
        default_factory=dict,
        description="Per-dependency state, keyed by dependency name.",
    )
    degraded: list[str] = Field(
        default_factory=list,
        description="Dependencies that reported a failure.",
    )


class StorageHealthResponse(BaseModel):
    """`GET /health/storage` payload exposing safe storage diagnostics (no secrets/paths)."""

    status: Literal["healthy", "unavailable"]
    backend: str
    initialized: bool
    accessible: bool
    rw_check: bool
    detail: str
