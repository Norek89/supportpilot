import base64
import binascii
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


class JobExecution(StrEnum):
    CELERY = "celery"
    INLINE = "inline"  # tests / single-process development


class EmbeddingProviderName(StrEnum):
    HTTP = "http"  # text-embeddings-inference serving BAAI/bge-m3
    FAKE = "fake"  # deterministic hashing embeddings for tests and CI


class LLMProviderName(StrEnum):
    ANTHROPIC = "anthropic"
    FAKE = "fake"


class BillingProviderName(StrEnum):
    NONE = "none"  # no billing: every company is unlimited (e.g. self-hosted single company)
    STRIPE = "stripe"
    FAKE = "fake"  # tests and CI: no calls to Stripe, real webhook signature checks


# Models a company may choose. Keys are Anthropic model IDs.
ALLOWED_LLM_MODELS = ("claude-haiku-4-5", "claude-sonnet-5-5")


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
    # Company registrations per client IP and hour (raised only for automated test stacks).
    register_rate_limit_per_hour: int = Field(default=5, ge=1)

    job_execution: JobExecution = JobExecution.CELERY

    # --- Knowledge base / files ---
    storage_path: str = "/data/uploads"
    # base64-encoded 32-byte key that wraps the per-company data keys (AES-256-GCM)
    storage_master_key: SecretStr
    max_upload_bytes: int = Field(default=20 * 1024 * 1024, ge=1024)
    max_pdf_pages: int = 500
    clamav_enabled: bool = True
    clamav_host: str = "clamav"
    clamav_port: int = 3310

    # --- Embeddings (ADR 0004) ---
    embedding_provider: EmbeddingProviderName = EmbeddingProviderName.HTTP
    embedding_url: str = "http://embeddings:80"
    embedding_model: str = "BAAI/bge-m3"

    # --- LLM (ADR 0003) ---
    llm_provider: LLMProviderName = LLMProviderName.ANTHROPIC
    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-haiku-4-5"
    llm_timeout_seconds: float = Field(default=30.0, gt=0)

    # --- Retrieval ---
    # Cosine similarity below which no answer is generated and a human takes over.
    retrieval_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    retrieval_top_k: int = Field(default=5, ge=1, le=20)
    max_question_chars: int = 2000

    # --- Live updates (SSE) ---
    sse_max_seconds: int = Field(default=300, ge=1)
    sse_heartbeat_seconds: float = Field(default=15.0, gt=0)

    # --- Billing (ADR 0015) ---
    billing_provider: BillingProviderName = BillingProviderName.NONE
    stripe_secret_key: SecretStr | None = None
    stripe_webhook_secret: SecretStr | None = None
    # Stripe price IDs (price_...) of the monthly plans.
    stripe_price_starter: str | None = None
    stripe_price_business: str | None = None
    stripe_price_pro: str | None = None
    billing_trial_days: int = Field(default=14, ge=1, le=90)
    # Days a company keeps full service while a payment is overdue.
    billing_grace_days: int = Field(default=7, ge=0, le=30)

    email_delivery: EmailDelivery = EmailDelivery.CELERY
    mail_from: str = "SupportPilot <no-reply@example.de>"
    # Contact of the platform operator, named in e-mails (e.g. to cancel a scheduled deletion).
    support_email: str | None = None
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = False
    smtp_ssl: bool = False

    @field_validator(
        "smtp_username",
        "smtp_password",
        "anthropic_api_key",
        "stripe_secret_key",
        "stripe_webhook_secret",
        "stripe_price_starter",
        "stripe_price_business",
        "stripe_price_pro",
        "support_email",
        mode="before",
    )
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
            if not self.clamav_enabled:
                raise ValueError("CLAMAV_ENABLED must be true in production")
            if (
                self.embedding_provider == EmbeddingProviderName.FAKE
                or self.llm_provider == LLMProviderName.FAKE
            ):
                raise ValueError("Fake AI providers are not allowed in production")
            if self.llm_provider == LLMProviderName.ANTHROPIC and not self.anthropic_api_key:
                raise ValueError("ANTHROPIC_API_KEY is required in production")
            if self.billing_provider == BillingProviderName.FAKE:
                raise ValueError("BILLING_PROVIDER=fake is not allowed in production")
        if self.billing_provider == BillingProviderName.STRIPE and not (
            self.stripe_secret_key
            and self.stripe_webhook_secret
            and self.stripe_price_starter
            and self.stripe_price_business
            and self.stripe_price_pro
        ):
            raise ValueError(
                "BILLING_PROVIDER=stripe requires STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET and "
                "STRIPE_PRICE_STARTER/BUSINESS/PRO"
            )
        if self.billing_provider == BillingProviderName.FAKE and not self.stripe_webhook_secret:
            raise ValueError("BILLING_PROVIDER=fake requires STRIPE_WEBHOOK_SECRET")
        return self

    @field_validator("storage_master_key")
    @classmethod
    def _valid_master_key(cls, value: SecretStr) -> SecretStr:
        try:
            raw = base64.b64decode(value.get_secret_value(), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("STORAGE_MASTER_KEY must be base64") from exc
        if len(raw) != 32:
            raise ValueError(
                "STORAGE_MASTER_KEY must decode to 32 bytes, e.g. "
                'python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"'
            )
        return value

    @field_validator("llm_model")
    @classmethod
    def _allowed_model(cls, value: str) -> str:
        if value not in ALLOWED_LLM_MODELS:
            raise ValueError(f"LLM_MODEL must be one of {ALLOWED_LLM_MODELS}")
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env == Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    return Settings()  # values come from the environment
