"""Authentication adapter (Auth0 OIDC + local demo token) and workspace RBAC.

Never conflates OIDC provider identity with Synaptix workspace authorization:
  - AuthAdapter verifies external JWTs (Auth0 RS256 JWKS when configured) or
    local development HMAC session tokens when Auth0 credentials are absent.
  - Synaptix persists `users`, `workspace_memberships`, and `role` (`owner/editor/viewer`).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db_session, set_tenant_context
from app.models.billing import RevokedToken
from app.models.workspace import ApiKey, User, WorkspaceMembership

ROLE_RANK: dict[str, int] = {"viewer": 1, "editor": 2, "owner": 3}

_bearer = HTTPBearer(auto_error=False)
_jwks_cache: dict[str, Any] = {}


@dataclass(frozen=True)
class VerifiedIdentity:
    """Normalized identity claim extracted by AuthAdapter."""

    auth_provider: str | None
    external_auth_sub: str | None
    email: str
    full_name: str
    email_verified: bool
    is_local_demo: bool = False


class AuthAdapter:
    """Provider-independent JWT verification & local dev token issuer (OD-02)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def issue_local_token(self, user: User, ttl_hours: int = 12) -> str:
        """Issue an HS256 token strictly when local account auth is enabled."""
        if not self._settings.local_account_auth_enabled:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Local authentication is disabled.",
            )
        bounded_hours = max(1, min(ttl_hours, 168))
        now = datetime.now(UTC)
        payload = {
            "jti": str(uuid.uuid4()),
            "sub": str(user.id),
            "email": user.email,
            "name": user.full_name,
            "provider": user.auth_provider or "local_demo",
            "iss": "synaptix-local-dev",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=bounded_hours)).timestamp()),
        }
        return str(jwt.encode(payload, self._settings.local_auth_secret, algorithm="HS256"))

    def create_signed_download_token(
        self, user_id: uuid.UUID, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> str:
        """Issue a short-lived HMAC-signed token scoped strictly to user + workspace + doc."""
        now = datetime.now(UTC)
        payload = {
            "purpose": "doc_download",
            "uid": str(user_id),
            "ws": str(workspace_id),
            "doc": str(document_id),
            "iss": "synaptix-file-signer",
            "iat": int(now.timestamp()),
            "exp": int(
                (now + timedelta(seconds=self._settings.signed_url_ttl_seconds)).timestamp()
            ),
        }
        return str(jwt.encode(payload, self._settings.local_auth_secret, algorithm="HS256"))

    def verify_signed_download_token(
        self, token: str
    ) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
        """Validate a signed download token and return `(user_id, workspace_id, doc_id)`."""
        try:
            claims = jwt.decode(
                token,
                self._settings.local_auth_secret,
                algorithms=["HS256"],
                issuer="synaptix-file-signer",
            )
            if claims.get("purpose") != "doc_download":
                raise HTTPException(status_code=403, detail="Invalid file token purpose.")
            return (
                uuid.UUID(str(claims["uid"])),
                uuid.UUID(str(claims["ws"])),
                uuid.UUID(str(claims["doc"])),
            )
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise HTTPException(
                status_code=401, detail="Signed download URL is invalid or expired."
            ) from exc

    def verify_bearer(self, token: str) -> VerifiedIdentity:
        """Verify either an Auth0 RS256 OIDC JWT or a local development HS256 token."""
        if self._settings.has_auth0:
            try:
                return self._verify_auth0_jwt(token)
            except HTTPException:
                if not self._settings.is_local:
                    raise
        if self._settings.local_account_auth_enabled:
            return self._verify_local_jwt(token)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials could not be verified.",
        )

    def _verify_auth0_jwt(self, token: str) -> VerifiedIdentity:
        domain = self._settings.auth0_domain.removeprefix("https://").rstrip("/")
        issuer = self._settings.auth0_issuer or f"https://{domain}/"
        jwks_url = f"https://{domain}/.well-known/jwks.json"
        if jwks_url not in _jwks_cache:
            with urllib.request.urlopen(jwks_url, timeout=5) as resp:
                _jwks_cache[jwks_url] = json.loads(resp.read().decode("utf-8"))
        jwks = _jwks_cache[jwks_url]
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        key_data = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if key_data is None:
            raise HTTPException(status_code=401, detail="Unknown signing key.")
        jwk = jwt.PyJWK.from_dict(key_data)
        claims = jwt.decode(
            token,
            key=jwk,
            algorithms=["RS256"],
            audience=self._settings.auth0_audience or None,
            issuer=issuer,
        )
        sub = str(claims.get("sub", ""))
        if not sub:
            raise HTTPException(status_code=401, detail="Missing OIDC sub claim.")
        email = str(claims.get("email") or f"{sub.replace('|', '_')}@oidc.local")
        return VerifiedIdentity(
            auth_provider="auth0",
            external_auth_sub=sub,
            email=email,
            full_name=str(claims.get("name") or email.split("@")[0]),
            email_verified=bool(claims.get("email_verified", False)),
            is_local_demo=False,
        )

    def _verify_local_jwt(self, token: str) -> VerifiedIdentity:
        try:
            claims = jwt.decode(
                token,
                self._settings.local_auth_secret,
                algorithms=["HS256"],
                issuer="synaptix-local-dev",
            )
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token.",
            ) from exc
        sub = str(claims.get("sub", ""))
        email = str(claims.get("email", ""))
        if not sub or not email:
            raise HTTPException(status_code=401, detail="Incomplete token claims.")
        return VerifiedIdentity(
            auth_provider=None,
            external_auth_sub=None,
            email=email,
            full_name=str(claims.get("name") or email.split("@")[0]),
            email_verified=True,
            is_local_demo=True,
        )


def hash_api_key(raw_key: str) -> str:
    """Hash a workspace API key for rest storage (OD-04)."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Return `(plaintext_once, prefix, sha256_hash)`."""
    raw = f"syn_{secrets.token_urlsafe(32)}"
    return raw, raw[:12], hash_api_key(raw)


def verify_password(plain: str, stored_hash: str) -> bool:
    """Verify salted PBKDF2 password hash for local fallback accounts."""
    try:
        salt_hex, digest_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    calc = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), bytes.fromhex(salt_hex), 120_000)
    return hmac.compare_digest(calc.hex(), digest_hex)


def hash_password(plain: str) -> str:
    """Create salted PBKDF2-HMAC-SHA256 hash without external native deps."""
    salt = secrets.token_bytes(16)
    calc = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${calc.hex()}"


async def get_or_sync_user(
    session: AsyncSession,
    identity: VerifiedIdentity,
) -> User:
    """Resolve user strictly by `(auth_provider, external_auth_sub)` then verified email."""
    if identity.auth_provider and identity.external_auth_sub:
        stmt = select(User).where(
            User.auth_provider == identity.auth_provider,
            User.external_auth_sub == identity.external_auth_sub,
        )
        user = (await session.execute(stmt)).scalar_one_or_none()
        if user is not None:
            return user

    user = (
        await session.execute(select(User).where(User.email == identity.email))
    ).scalar_one_or_none()
    if user is not None:
        if identity.auth_provider and identity.external_auth_sub and identity.email_verified:
            user.auth_provider = identity.auth_provider
            user.external_auth_sub = identity.external_auth_sub
            await session.commit()
        return user

    user = User(
        email=identity.email,
        full_name=identity.full_name,
        password_hash=None,
        auth_provider=identity.auth_provider,
        external_auth_sub=identity.external_auth_sub,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> User:
    """Resolve authenticated Synaptix user via Bearer token or workspace API key."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization Bearer token.",
        )

    token = credentials.credentials
    if token.startswith("syn_"):
        key_hash = hash_api_key(token)
        api_key = (
            await session.execute(
                select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
            )
        ).scalar_one_or_none()
        if api_key is None or (
            api_key.expires_at is not None and api_key.expires_at < datetime.now(UTC)
        ):
            raise HTTPException(status_code=401, detail="Invalid or expired API key.")
        api_key.last_used_at = datetime.now(UTC)
        if api_key.created_by_user_id:
            usr = await session.get(User, api_key.created_by_user_id)
            if usr is not None and usr.is_active:
                await session.commit()
                return usr

    adapter = AuthAdapter(settings)
    identity = adapter.verify_bearer(token)
    if identity.is_local_demo:
        # Sub holds local UUID when issued by issue_local_token; also check server revocation.
        try:
            claims = jwt.decode(
                token,
                settings.local_auth_secret,
                algorithms=["HS256"],
                issuer="synaptix-local-dev",
            )
            jti = claims.get("jti")
            if jti:
                revoked = (
                    await session.execute(select(RevokedToken.id).where(RevokedToken.jti == jti))
                ).scalar_one_or_none()
                if revoked is not None:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="Session has been signed out.",
                    )
            uid = uuid.UUID(claims["sub"])
            usr = await session.get(User, uid)
            if usr is not None and usr.is_active:
                return usr
        except HTTPException:
            raise
        except Exception:
            pass
    user = await get_or_sync_user(session, identity)
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled.")
    return user


async def authorize_workspace(
    workspace_id: uuid.UUID,
    user: User,
    session: AsyncSession,
    min_role: str = "viewer",
) -> WorkspaceMembership:
    """Verify Synaptix workspace membership and bind PostgreSQL RLS tenant context."""
    membership = (
        await session.execute(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status_code=403, detail="Workspace access denied.")
    if ROLE_RANK.get(membership.role, 0) < ROLE_RANK.get(min_role, 1):
        raise HTTPException(
            status_code=403,
            detail=f"Requires '{min_role}' role or higher.",
        )
    await set_tenant_context(session, workspace_id=workspace_id, user_id=user.id)
    return membership


def require_workspace(min_role: str = "viewer") -> Any:
    """FastAPI dependency factory enforcing workspace RBAC + tenant RLS context."""

    async def _dep(
        workspace_id: uuid.UUID = Path(...),
        user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_db_session),
    ) -> WorkspaceMembership:
        return await authorize_workspace(workspace_id, user, session, min_role=min_role)

    return _dep
