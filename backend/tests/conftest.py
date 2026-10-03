"""Test setup: a real PostgreSQL database (roles app_user/app_platform must exist).

Connection URLs come from TEST_DATABASE_URL, TEST_DATABASE_PLATFORM_URL and
TEST_DATABASE_MIGRATION_URL. The database is migrated from scratch once per session and all
tables are truncated between tests.
"""

import base64
import os
import re
import tempfile
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

_DEFAULTS = {
    "TEST_DATABASE_URL": "postgresql+asyncpg://app_user:app_user@localhost:5432/supportpilot_test",
    "TEST_DATABASE_PLATFORM_URL": (
        "postgresql+asyncpg://app_platform:app_platform@localhost:5432/supportpilot_test"
    ),
    "TEST_DATABASE_MIGRATION_URL": (
        "postgresql+asyncpg://supportpilot_owner:supportpilot_owner@localhost:5432/supportpilot_test"
    ),
}
for key, value in _DEFAULTS.items():
    os.environ.setdefault(key, value)

os.environ.update(
    {
        "APP_ENV": "test",
        "JWT_SECRET": "test-secret-" + "x" * 40,
        "COOKIE_SECURE": "false",
        "FRONTEND_URL": "http://app.test",
        "RATE_LIMIT_BACKEND": "memory",
        "EMAIL_DELIVERY": "inline",
        "JOB_EXECUTION": "inline",
        "STORAGE_PATH": tempfile.mkdtemp(prefix="supportpilot-test-storage-"),
        "STORAGE_MASTER_KEY": base64.b64encode(b"k" * 32).decode(),
        "CLAMAV_ENABLED": "false",
        "EMBEDDING_PROVIDER": "fake",
        "LLM_PROVIDER": "fake",
        # Calibrated for the fake hashing embedder (bge-m3 in production uses ~0.5).
        "RETRIEVAL_THRESHOLD": "0.2",
        "SSE_MAX_SECONDS": "1",
        "BILLING_PROVIDER": "fake",
        "STRIPE_WEBHOOK_SECRET": "whsec_test_secret",
        "SSE_HEARTBEAT_SECONDS": "0.2",
        "DATABASE_URL": os.environ["TEST_DATABASE_URL"],
        "DATABASE_PLATFORM_URL": os.environ["TEST_DATABASE_PLATFORM_URL"],
        "DATABASE_MIGRATION_URL": os.environ["TEST_DATABASE_MIGRATION_URL"],
    }
)

from app.config import Settings, get_settings  # noqa: E402
from app.core.rate_limit import get_rate_limiter  # noqa: E402
from app.mail.rendering import RenderedEmail  # noqa: E402
from app.mail.sender import InlineDispatcher, MemoryMailer, init_dispatcher  # noqa: E402
from app.main import create_app  # noqa: E402
from app.providers.llm import FakeLLMProvider  # noqa: E402
from app.providers.registry import init_providers  # noqa: E402
from app.providers.scanner import ScanResult  # noqa: E402

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGIN = "http://app.test"
PASSWORD = "Sehr-sicheres-Passwort-42"
# Standard anti-virus test string (harmless); split so this file is not flagged itself.
EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


class EicarScanner:
    """Test double for ClamAV: flags the EICAR test signature."""

    async def scan(self, data: bytes) -> ScanResult:
        if b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" in data:
            return ScanResult(clean=False, signature="Eicar-Test-Signature")
        return ScanResult(clean=True)


@pytest.fixture(scope="session")
def settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> None:
    config = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    config.set_main_option("script_location", os.path.join(BACKEND_DIR, "migrations"))
    config.attributes["url"] = os.environ["TEST_DATABASE_MIGRATION_URL"]
    command.downgrade(config, "base")
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
async def owner_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(os.environ["TEST_DATABASE_MIGRATION_URL"])
    yield engine
    await engine.dispose()


@pytest.fixture(autouse=True)
async def _clean_tables(owner_engine: AsyncEngine) -> AsyncIterator[None]:
    yield
    async with owner_engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                "AND tablename <> 'alembic_version'"
            )
        )
        tables: list[str] = list(result.scalars())
        await conn.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))


@pytest.fixture
def mailer() -> MemoryMailer:
    return MemoryMailer()


@pytest.fixture
def fake_llm() -> FakeLLMProvider:
    return FakeLLMProvider()


@pytest.fixture
async def app(
    settings: Settings, mailer: MemoryMailer, fake_llm: FakeLLMProvider
) -> AsyncIterator[FastAPI]:
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        init_dispatcher(settings, InlineDispatcher(mailer))
        init_providers(settings, llm=fake_llm, scanner=EicarScanner())
        await get_rate_limiter().store.reset()
        yield application


@pytest.fixture
async def app_client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield c


@pytest.fixture
async def second_browser(app: FastAPI, mailer: MemoryMailer) -> AsyncIterator["Api"]:
    """An independent client with its own cookie jar (e.g. another user's browser)."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield Api(c, mailer)


@dataclass
class Api:
    """Thin helper that behaves like the browser frontend (CSRF header, Origin)."""

    client: AsyncClient
    mailer: MemoryMailer

    async def csrf(self) -> str:
        response = await self.client.get("/api/v1/auth/csrf")
        return str(response.json()["csrf_token"])

    async def post(self, path: str, json: object | None = None, **kwargs: object):  # type: ignore[no-untyped-def]
        token = self.client.cookies.get("sp_csrf") or await self.csrf()
        headers = {"X-CSRF-Token": token, "Origin": ORIGIN}
        return await self.client.post(path, json=json, headers=headers, **kwargs)  # type: ignore[arg-type]

    async def patch(self, path: str, json: object | None = None):  # type: ignore[no-untyped-def]
        token = self.client.cookies.get("sp_csrf") or await self.csrf()
        return await self.client.patch(
            path, json=json, headers={"X-CSRF-Token": token, "Origin": ORIGIN}
        )

    async def get(self, path: str):  # type: ignore[no-untyped-def]
        return await self.client.get(path)

    async def delete(self, path: str):  # type: ignore[no-untyped-def]
        token = self.client.cookies.get("sp_csrf") or await self.csrf()
        return await self.client.delete(path, headers={"X-CSRF-Token": token, "Origin": ORIGIN})

    async def upload(self, filename: str, data: bytes, title: str | None = None):  # type: ignore[no-untyped-def]
        token = self.client.cookies.get("sp_csrf") or await self.csrf()
        return await self.client.post(
            "/api/v1/knowledge/documents",
            files={"file": (filename, data, "application/octet-stream")},
            data={"title": title} if title else None,
            headers={"X-CSRF-Token": token, "Origin": ORIGIN},
        )

    async def ask(self, question: str):  # type: ignore[no-untyped-def]
        return await self.post("/api/v1/knowledge/test-query", {"question": question})

    def last_mail_to(self, address: str) -> RenderedEmail:
        for to, email in reversed(self.mailer.outbox):
            if to == address:
                return email
        raise AssertionError(f"no e-mail sent to {address}")

    def token_from_mail(self, address: str) -> str:
        match = re.search(r"token=([A-Za-z0-9_\-]+)", self.last_mail_to(address).text)
        assert match, "no token link in e-mail"
        return match.group(1)

    async def register_and_verify(
        self, email: str, company: str = "Muster GmbH", password: str = PASSWORD
    ) -> None:
        response = await self.post(
            "/api/v1/auth/register",
            {
                "company_name": company,
                "full_name": "Erika Muster",
                "email": email,
                "password": password,
                "accept_terms": True,
            },
        )
        assert response.status_code == 202, response.text
        response = await self.post(
            "/api/v1/auth/verify-email", {"token": self.token_from_mail(email)}
        )
        assert response.status_code == 204, response.text

    async def login(self, email: str, password: str = PASSWORD):  # type: ignore[no-untyped-def]
        return await self.post("/api/v1/auth/login", {"email": email, "password": password})


@pytest.fixture
def api(app_client: AsyncClient, mailer: MemoryMailer) -> Api:
    return Api(app_client, mailer)
