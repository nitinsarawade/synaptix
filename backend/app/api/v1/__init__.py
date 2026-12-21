"""API v1 router aggregator."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    access,
    auth,
    billing,
    chat,
    documents,
    intelligence,
    organization,
    policies,
    workspaces,
)

router = APIRouter(prefix="/api/v1")
router.include_router(auth.router)
router.include_router(billing.router)
router.include_router(workspaces.router)
router.include_router(access.router)
router.include_router(organization.router)
router.include_router(policies.router)
router.include_router(documents.router)
router.include_router(chat.router)
router.include_router(intelligence.router)
