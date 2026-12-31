"""Tests for guarded team staging seed script and Render/Settings URL normalization."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

_API_ROOT = Path(__file__).resolve().parents[1]
if str(_API_ROOT) not in sys.path:
    sys.path.insert(0, str(_API_ROOT))

from scripts.seed_team_staging import (  # noqa: E402
    STAGING_ACCOUNTS,
    ProductionSeedBlockedError,
    assert_not_production,
    run_seed,
)

from app.settings import Settings  # noqa: E402

_TEST_KEY = "e" * 64


def test_seed_team_staging_blocks_production_fail_closed() -> None:
    """Hard fail-closed guard must refuse execution when APP_ENV == production."""
    for env_val in ("production", "PRODUCTION", " Production "):
        with pytest.raises(ProductionSeedBlockedError):
            assert_not_production(env_val)

    # Non-production environments are permitted
    assert_not_production("staging")
    assert_not_production("development")

    prod_settings = Settings(
        app_env="production",
        debug=False,
        jwt_secret=_TEST_KEY,
        allowed_origins="https://app.shravncare.in",
        database_url="postgresql+asyncpg://user:pass@db.internal:5432/shravncare",
        persistence_mode="postgres",
        adapter_mode="prod",
        razorpay_key_id="test-id",
        razorpay_key_secret="test-key",
        razorpay_webhook_secret="test-hook",
        sentry_dsn="https://example.invalid/1",
        msg91_auth_key="test-sms",
        aws_s3_bucket_documents="shravncare-prod-docs",
    )
    with pytest.raises(ProductionSeedBlockedError):
        asyncio.run(run_seed(prod_settings))

    # All 5 QA roles are present in staging seed accounts
    all_roles = {role for acct in STAGING_ACCOUNTS for role in acct.roles}
    assert {"master_admin", "care_coordinator", "platform_finance", "clinician", "customer"} <= all_roles


def test_settings_normalizes_render_postgres_url_and_cors_origins_alias() -> None:
    """Render's postgres:// / postgresql:// URLs normalize to postgresql+asyncpg:// and CORS_ORIGINS works."""
    s1 = Settings(
        app_env="staging",
        jwt_secret=_TEST_KEY,
        persistence_mode="postgres",
        adapter_mode="fake",
        database_url="postgres://shravncare:pw@dpg-123.singapore-postgres.render.com/shravncare",
        CORS_ORIGINS="https://app.netlify.app,https://landing.netlify.app",  # type: ignore[call-arg]
    )
    assert s1.database_url.startswith("postgresql+asyncpg://")
    assert s1.cors_origins_list == ["https://app.netlify.app", "https://landing.netlify.app"]

    s2 = Settings(
        app_env="staging",
        jwt_secret=_TEST_KEY,
        persistence_mode="postgres",
        adapter_mode="fake",
        database_url="postgresql://shravncare:pw@dpg-123.singapore-postgres.render.com/shravncare",
        allowed_origins="https://app.netlify.app",
    )
    assert s2.database_url.startswith("postgresql+asyncpg://")
