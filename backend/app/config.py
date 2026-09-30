from enum import StrEnum
from functools import lru_cache

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class EmailDelivery(StrEnum):
    CELERY = "celery"
    INLINE = "inline"


class RateLimitBackend(StrEnum):
    REDIS = "redis"
    MEMORY = "memory"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    frontend_url: str = "http://localhost:3000"

    jwt_secret: SecretStr = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    refresh_token_ttl_days: int = Field(default=14, ge=1, le=90)
    email_verification_ttl_hours: int = 48
    password_reset_ttl_minutes: int = 60
    invitation_ttl_hours: int = 72
    cookie_secure: bool = True

    database_url: PostgresDsn
    database_platform_url: PostgresDsn
    database_migration_url: PostgresDsn | None = None

    redis_url: RedisDsn = RedisDsn("redis://localhost:6379/0")
    rate_limit_backend: RateLimitBackend = RateLimitBackend.REDIS

    email_delivery: EmailDelivery = EmailDelivery.CELERY
    mail_from: str = "SupportPilot <no-reply@example.de>"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = False
    smtp_ssl: bool = False

    @field_validator("smtp_username", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        return value or None

    @model_validator(mode="after")
    def _production_safety(self) -> "Settings":
        if self.app_env == Environment.PRODUCTION:
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if "change-me" in self.jwt_secret.get_secret_value():
                raise ValueError("JWT_SECRET still contains the example value")
            if not self.frontend_url.startswith("https://"):
                raise ValueError("FRONTEND_URL must use https in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
