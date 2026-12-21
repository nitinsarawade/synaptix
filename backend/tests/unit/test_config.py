"""Configuration contract tests."""

from __future__ import annotations

import pytest

from app.core.config import Settings


def test_field_defaults_are_local_and_non_secret() -> None:
    # Read the declared defaults rather than an instance, because the test
    # environment sets APP_ENV and DATABASE_URL on purpose.
    defaults = Settings.model_fields

    assert defaults["app_name"].default == "synaptix-api"
    assert defaults["app_version"].default == "0.1.0"
    database_default = defaults["database_url"].default
    assert database_default.startswith("postgresql+asyncpg://")
    # Guard: no real credential may ship as a default.
    assert "change-me" in database_default


def test_test_environment_is_still_local_grade() -> None:
    assert Settings(_env_file=None).is_local is True


def test_cors_origins_are_parsed_into_a_list() -> None:
    settings = Settings(
        _env_file=None,
        cors_allowed_origins="http://localhost:3000, http://127.0.0.1:3000 ,",
    )

    assert settings.allowed_origins == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_production_environment_disables_local_tooling() -> None:
    settings = Settings(_env_file=None, app_env="production")

    assert settings.is_local is False


@pytest.mark.parametrize("value", [0, -1, 31])
def test_health_timeout_must_be_within_bounds(value: int) -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, health_check_timeout_seconds=value)
