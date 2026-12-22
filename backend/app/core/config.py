"""Typed application configuration.

Configuration is read from environment variables (and the root `.env` file for
local development). No secrets are hard-coded and no application module reads
`os.environ` directly: everything goes through `Settings`.

Reference: DOC-04 §13 (observability), DOC-09 §8 (environment configuration).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The application is started either from `backend/` (local development) or from
# `/app` inside the container, so both candidate paths are checked.
_ENV_FILES = (".env", "../.env")


class Settings(BaseSettings):
    """Runtime configuration for the FastAPI gateway and Celery workers."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # -- Application ---------------------------------------------------------
    app_name: str = "synaptix-api"
    app_version: str = "0.1.0"
    app_env: Literal["local", "staging", "production", "test"] = "local"
    log_level: str = "INFO"

    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # Comma-separated list; exposed as a list via `allowed_origins`.
    cors_allowed_origins: str = (
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:3001,http://127.0.0.1:3001"
    )

    health_check_timeout_seconds: float = Field(default=3.0, gt=0, le=30)

    # -- Database -------------------------------------------------------------
    # The environment template selects SQLite for the safe zero-service local
    # setup. Keep the field default compatible with the existing configuration
    # contract when no environment file is present.
    database_url: str = "postgresql+asyncpg://synaptix:change-me-local-only@localhost:5432/synaptix"
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    database_echo: bool = False

    # -- Redis 7 + Celery (DR-03) -------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    celery_worker_concurrency: int = Field(default=2, ge=1, le=32)

    # -- Object storage (DR-05) ---------------------------------------------
    storage_backend: Literal["auto", "local", "s3"] = "auto"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_region: str = "us-east-1"
    s3_use_ssl: bool = False
    s3_access_key_id: str = "synaptix-minio"
    s3_secret_access_key: str = "change-me-local-only"
    s3_bucket_name: str = "synaptix-local"
    local_storage_dir: str = ".synaptix_local_storage"
    enable_local_storage_fallback: bool = True

    # -- Auth0 OIDC & local fallback (OD-02) --------------------------------
    auth0_domain: str = ""
    auth0_client_id: str = ""
    auth0_client_secret: str = ""
    auth0_audience: str = ""
    auth0_issuer: str = ""
    local_auth_secret: str = "change-me-local-dev-session-only"
    allow_local_accounts: bool = False

    # -- AI Providers & RAG parameters (OD-01, OD-05, OD-06) ----------------
    openai_api_key: str = ""
    gemini_api_key: str = ""
    cohere_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(default=1536, ge=128, le=4096)
    llm_primary_model: str = "gemini-3.8-flash"
    llm_fallback_model: str = "gpt-5.4-mini"
    reranker_model: str = "rerank-v5.0-fast"
    reranker_timeout_ms: int = Field(default=800, ge=50, le=10000)
    reranker_cutoff: float = Field(default=0.35, ge=0.0, le=1.0)
    cosine_fallback_cutoff: float = Field(default=0.55, ge=0.0, le=1.0)

    # -- Upload & concurrency limits (OD-07, OD-13) -------------------------
    max_upload_bytes: int = 50 * 1024 * 1024  # 50 MiB = 52,428,800 bytes
    signed_url_ttl_seconds: int = Field(default=300, ge=30, le=3600)

    # -- Billing provider placeholders (prototype mode in M2) ---------------
    billing_provider: str = "prototype"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # -- Logging / privacy ---------------------------------------------------
    log_redaction_enabled: bool = True

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """Use the asyncpg driver for managed PostgreSQL URLs (Render, Neon, Supabase)."""
        if value.startswith("postgres://"):
            return "postgresql+asyncpg://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            return "postgresql+asyncpg://" + value[len("postgresql://") :]
        return value

    @property
    def has_auth0(self) -> bool:
        """True only when non-placeholder Auth0 domain/audience are configured."""
        return bool(
            self.auth0_domain
            and "your-tenant" not in self.auth0_domain
            and "example" not in self.auth0_domain
        )

    @property
    def has_openai_key(self) -> bool:
        return bool(
            self.openai_api_key
            and not self.openai_api_key.startswith("sk-your-")
            and "placeholder" not in self.openai_api_key.lower()
        )

    @property
    def has_gemini_key(self) -> bool:
        return bool(
            self.gemini_api_key
            and "your-gemini" not in self.gemini_api_key.lower()
            and "placeholder" not in self.gemini_api_key.lower()
        )

    @property
    def has_cohere_key(self) -> bool:
        return bool(
            self.cohere_api_key
            and "your-cohere" not in self.cohere_api_key.lower()
            and "placeholder" not in self.cohere_api_key.lower()
        )

    @property
    def allowed_origins(self) -> list[str]:
        """CORS origins as a normalised list."""
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @property
    def is_local(self) -> bool:
        """Whether the process runs in a developer environment."""
        return self.app_env in {"local", "test"}

    @property
    def local_account_auth_enabled(self) -> bool:
        """Whether email/password accounts are available.

        Local environments always allow them. Deployed environments allow them
        only with an explicit opt-in and only while Auth0 OIDC is not configured.
        """
        return self.is_local or (self.allow_local_accounts and not self.has_auth0)

    @property
    def has_external_s3_config(self) -> bool:
        """True only when non-placeholder private S3/MinIO object storage is configured."""
        return bool(
            self.s3_endpoint_url
            and self.s3_bucket_name
            and self.s3_access_key_id
            and self.s3_secret_access_key
            and "change-me" not in self.s3_secret_access_key.lower()
            and "placeholder" not in self.s3_secret_access_key.lower()
            and "localhost" not in self.s3_endpoint_url.lower()
            and "127.0.0.1" not in self.s3_endpoint_url.lower()
        )

    @property
    def resolved_storage_backend(self) -> Literal["local_filesystem", "s3_minio"]:
        """Determine the active object storage adapter cleanly per environment."""
        if self.storage_backend == "s3":
            return "s3_minio"
        if self.storage_backend == "local":
            return "local_filesystem"
        if not self.is_local:
            return "s3_minio"
        if not self.enable_local_storage_fallback or self.s3_endpoint_url.startswith(
            "http://minio:"
        ):
            return "s3_minio"
        if self.has_external_s3_config:
            return "s3_minio"
        return "local_filesystem"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()
