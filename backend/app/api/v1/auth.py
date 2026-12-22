"""Authentication routes (Auth0 OIDC, local account auth, & local demo adapter — OD-02)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import (
    AuthAdapter,
    VerifiedIdentity,
    get_current_user,
    get_or_sync_user,
    hash_password,
    verify_password,
)
from app.core.security_middleware import rate_limiter
from app.db.session import get_db_session
from app.models.billing import RevokedToken
from app.models.organization import Role, RoleAssignment
from app.models.workflow import AuditEvent
from app.models.workspace import User, Workspace, WorkspaceMembership
from app.services.permission_service import assignment_is_active, ensure_default_roles
from app.services.storage_service import ALLOWED_EXTENSIONS

router = APIRouter(prefix="/auth", tags=["auth"])


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
        raise ValueError("Invalid email address format.")
    return cleaned


class DemoLoginRequest(BaseModel):
    email: str = Field(default="demo@synaptix.local", min_length=3, max_length=320)
    full_name: str = "Synaptix Researcher"
    workspace_name: str = "Synaptix Research Workspace"
    workspace_type: Literal["education", "business", "research"] = "research"
    remember_me: bool = True

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class PasswordRegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    workspace_name: str = Field(default="My Workspace", min_length=2, max_length=120)
    workspace_type: Literal["education", "business", "research"] = "research"
    remember_me: bool = True

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class PasswordLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = True

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        return _normalize_email(value)


@router.get("/config")
async def get_auth_config(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    """Report configured auth providers & upload limits without leaking secrets."""
    return {
        "auth_mode": "auth0_oidc" if settings.has_auth0 else "local_workspace",
        "auth0_configured": settings.has_auth0,
        "auth0_domain": settings.auth0_domain if settings.has_auth0 else None,
        "password_auth_enabled": settings.local_account_auth_enabled,
        "demo_access_enabled": settings.is_local,
        "environment": settings.app_env,
        "max_upload_bytes": settings.max_upload_bytes,
        "max_upload_mb": settings.max_upload_bytes // (1024 * 1024),
        "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
    }


async def _ensure_default_workspace(
    session: AsyncSession,
    user: User,
    workspace_name: str,
    workspace_type: str = "research",
) -> Workspace | None:
    membership = (
        (
            await session.execute(
                select(WorkspaceMembership).where(WorkspaceMembership.user_id == user.id)
            )
        )
        .scalars()
        .first()
    )
    if membership is None:
        ws = Workspace(
            name=workspace_name.strip() or "My Workspace",
            slug=f"ws-{str(user.id)[:8]}",
            workspace_type=workspace_type,
            settings_json={"theme": "light", "ocr_mode": "auto_fallback"},
        )
        session.add(ws)
        await session.flush()
        session.add(WorkspaceMembership(workspace_id=ws.id, user_id=user.id, role="owner"))
        await session.commit()
        await ensure_default_roles(session, ws)
        return ws
    return await session.get(Workspace, membership.workspace_id)


@router.get("/me")
async def get_me(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Return authenticated user profile and workspace memberships."""
    rows = (
        await session.execute(
            select(WorkspaceMembership, Workspace)
            .join(Workspace, Workspace.id == WorkspaceMembership.workspace_id)
            .where(WorkspaceMembership.user_id == user.id)
        )
    ).all()
    assignment_rows = (
        await session.execute(
            select(RoleAssignment, Role)
            .join(Role, Role.id == RoleAssignment.role_id)
            .where(RoleAssignment.user_id == user.id)
        )
    ).all()
    role_names: dict[str, list[str]] = {}
    for assignment, role in assignment_rows:
        if assignment_is_active(assignment):
            role_names.setdefault(str(assignment.workspace_id), []).append(role.name)
    return {
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "auth_provider": user.auth_provider,
            "has_external_identity": user.external_auth_sub is not None,
        },
        "auth_mode": "auth0_oidc" if settings.has_auth0 else "local_demo_adapter",
        "workspaces": [
            {
                "id": str(ws.id),
                "name": ws.name,
                "slug": ws.slug,
                "role": m.role,
                "workspace_type": ws.workspace_type,
                "assigned_roles": sorted(set(role_names.get(str(ws.id), []))),
            }
            for m, ws in rows
        ],
    }


@router.post("/sync")
async def sync_profile(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Idempotently provision/sync user profile from Bearer OIDC JWT."""
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token.")
    token = auth_header.split(" ", 1)[1].strip()
    identity = AuthAdapter(settings).verify_bearer(token)
    user = await get_or_sync_user(session, identity)
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name}


@router.post("/register", status_code=201)
async def register_local_account(
    payload: PasswordRegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Create a local email/password account when local authentication is enabled."""
    if not settings.local_account_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Local account registration is disabled.",
        )
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"register:{client_ip}", limit=20, window_seconds=60)
    existing = (
        await session.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please sign in instead.",
        )

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        auth_provider=None,
        external_auth_sub=None,
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)

    default_ws = await _ensure_default_workspace(
        session, user, payload.workspace_name, payload.workspace_type
    )
    ttl = 168 if payload.remember_me else 12
    token = AuthAdapter(settings).issue_local_token(user, ttl_hours=ttl)
    return {
        "access_token": token,
        "token_type": "bearer",
        "auth_mode": "local_password",
        "user": {"id": str(user.id), "email": user.email, "full_name": user.full_name},
        "default_workspace": (
            {
                "id": str(default_ws.id),
                "name": default_ws.name,
                "slug": default_ws.slug,
                "workspace_type": default_ws.workspace_type,
            }
            if default_ws
            else None
        ),
    }


@router.post("/login")
async def login_local_account(
    payload: PasswordLoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Authenticate an existing local account using email + scrypt password."""
    if not settings.local_account_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Local password login is disabled.",
        )
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"login:{client_ip}:{payload.email}", limit=30, window_seconds=60)
    user = (
        await session.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "This account has no password set (it was created with demo or SSO access). "
                "Use Demo Access or register a new account."
            ),
        )
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    default_ws = await _ensure_default_workspace(session, user, "My Workspace")
    ttl = 168 if payload.remember_me else 12
    token = AuthAdapter(settings).issue_local_token(user, ttl_hours=ttl)
    return {
        "access_token": token,
        "token_type": "bearer",
        "auth_mode": "local_password",
        "user": {"id": str(user.id), "email": user.email, "full_name": user.full_name},
        "default_workspace": (
            {
                "id": str(default_ws.id),
                "name": default_ws.name,
                "slug": default_ws.slug,
                "workspace_type": default_ws.workspace_type,
            }
            if default_ws
            else None
        ),
    }


@router.post("/demo-login")
async def demo_login(
    payload: DemoLoginRequest,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Local development/exhibition demo login helper when Auth0 OIDC is not provisioned."""
    if not settings.is_local:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is only permitted in local/test environments.",
        )

    identity = VerifiedIdentity(
        auth_provider=None,
        external_auth_sub=None,
        email=str(payload.email),
        full_name=payload.full_name.strip() or "Synaptix Researcher",
        email_verified=True,
        is_local_demo=True,
    )
    user = await get_or_sync_user(session, identity)
    default_ws = await _ensure_default_workspace(
        session, user, payload.workspace_name, payload.workspace_type
    )

    ttl = 168 if payload.remember_me else 12
    token = AuthAdapter(settings).issue_local_token(user, ttl_hours=ttl)
    return {
        "access_token": token,
        "token_type": "bearer",
        "auth_mode": "local_demo_adapter",
        "user": {"id": str(user.id), "email": user.email, "full_name": user.full_name},
        "default_workspace": (
            {
                "id": str(default_ws.id),
                "name": default_ws.name,
                "slug": default_ws.slug,
                "workspace_type": default_ws.workspace_type,
            }
            if default_ws
            else None
        ),
    }


@router.post("/logout")
async def logout(
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Revoke active local session JTI on the server and record sign-out audit event."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        if not token.startswith("syn_") and settings.local_account_auth_enabled:
            try:
                claims = jwt.decode(
                    token,
                    settings.local_auth_secret,
                    algorithms=["HS256"],
                    issuer="synaptix-local-dev",
                )
                jti = claims.get("jti")
                exp = claims.get("exp")
                if jti:
                    exists = (
                        await session.execute(
                            select(RevokedToken.id).where(RevokedToken.jti == jti)
                        )
                    ).scalar_one_or_none()
                    if exists is None:
                        session.add(
                            RevokedToken(
                                jti=str(jti),
                                user_id=user.id,
                                expires_at=(
                                    datetime.fromtimestamp(int(exp), tz=UTC) if exp else None
                                ),
                            )
                        )
            except Exception:
                pass

    membership = (
        (
            await session.execute(
                select(WorkspaceMembership).where(WorkspaceMembership.user_id == user.id)
            )
        )
        .scalars()
        .first()
    )
    if membership is not None:
        session.add(
            AuditEvent(
                workspace_id=membership.workspace_id,
                actor_user_id=user.id,
                event_type="auth.logout",
                resource_type="user",
                resource_id=str(user.id),
                metadata_json={"action": "signed_out"},
            )
        )
    await session.commit()
    return {"status": "signed_out"}
