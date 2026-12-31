"""Application configuration with fail-fast production validation (ShravnCare)."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_HEX_PATTERN = re.compile(r"^[0-9a-fA-F]+$")
_DEFAULT_DEV_JWT = "0" * 64


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment / Secrets Manager."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "2.0.0"
    debug: bool = False

    api_host: str = "0.0.0.0"  # noqa: S104  # nosec B104
    api_port: int = 8000
    allowed_origins: str = Field(
        default="http://localhost:3000",
        validation_alias=AliasChoices("ALLOWED_ORIGINS", "CORS_ORIGINS"),
    )

    jwt_secret: str = Field(default=_DEFAULT_DEV_JWT)
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    database_url: str = "postgresql+asyncpg://shravancare@localhost:5432/shravancare"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # Hexagonal adapter mode (ADR-007) & Persistence mode
    adapter_mode: Literal["fake", "prod"] = "fake"
    persistence_mode: Literal["memory", "postgres"] = "memory"

    # Optional & editable free trial policy
    trial_enabled: bool = False
    default_trial_days: int = Field(default=14, ge=0)

    # External emergency transport partner SLA config (ADR-009)
    transport_partner_api_key: str = ""
    primary_transport_vendor_code: str = "red_health_tricity"
    secondary_transport_vendor_code: str = "tricity_als_backup"

    # Production-only required secrets & provider config
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    google_oauth_enabled: bool = False
    google_oauth_client_id: str = ""
    sentry_dsn: str = ""
    msg91_auth_key: str = ""
    msg91_sender_id: str = "SHRAVN"
    fcm_project_id: str = ""
    fcm_bearer_token: str = ""
    ses_sender_email: str = "noreply@shravncare.in"
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    google_maps_api_key: str = ""
    aws_region: str = "ap-south-1"
    aws_s3_bucket_documents: str = ""

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if value.startswith("postgres://"):
            return "postgresql+asyncpg://" + value.removeprefix("postgres://")
        if value.startswith("postgresql://"):
            return "postgresql+asyncpg://" + value.removeprefix("postgresql://")
        return value

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret_format(cls, value: str) -> str:
        if len(value) < 64 or not _HEX_PATTERN.match(value):
            raise ValueError("JWT_SECRET must be at least 64 hexadecimal characters")
        return value

    @model_validator(mode="after")
    def validate_production_invariants(self) -> Settings:
        origins = self.cors_origins_list
        if self.app_env in ("staging", "production"):
            if self.debug:
                raise ValueError("DEBUG must be false in staging and production")
            if self.jwt_secret == _DEFAULT_DEV_JWT:
                raise ValueError(
                    "JWT_SECRET must not use the default development value in staging/production"
                )
            if not origins or "*" in origins:
                raise ValueError(
                    "Wildcard CORS ('*') or empty ALLOWED_ORIGINS forbidden in staging/production"
                )
            if not self.database_url or "devpassword" in self.database_url:
                raise ValueError(
                    "DATABASE_URL must be explicitly configured without devpassword "
                    "in staging/production"
                )
            if self.persistence_mode == "memory":
                raise ValueError(
                    "PERSISTENCE_MODE='memory' is forbidden in staging/production; "
                    "use 'postgres'"
                )
        if self.google_oauth_enabled and not self.google_oauth_client_id.strip():
            raise ValueError("GOOGLE_OAUTH_CLIENT_ID is required when GOOGLE_OAUTH_ENABLED is true")
        if self.app_env == "production":
            if self.adapter_mode == "fake":
                raise ValueError("ADAPTER_MODE='fake' is forbidden in production")
            if not self.razorpay_key_id or not self.razorpay_key_secret:
                raise ValueError("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET are required in prod")
            if not self.razorpay_webhook_secret:
                raise ValueError("RAZORPAY_WEBHOOK_SECRET is required in production")
            if not self.sentry_dsn:
                raise ValueError("SENTRY_DSN is required in production")
            if not self.msg91_auth_key:
                raise ValueError("MSG91_AUTH_KEY is required in production")
            if not self.aws_s3_bucket_documents:
                raise ValueError("AWS_S3_BUCKET_DOCUMENTS is required in production")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
