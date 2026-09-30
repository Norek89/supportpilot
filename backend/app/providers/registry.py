"""Builds the configured providers once per process; tests inject replacements."""

import base64
from dataclasses import dataclass, replace
from typing import Any

from app.config import EmbeddingProviderName, LLMProviderName, Settings
from app.core.crypto import EnvelopeCipher
from app.providers.embeddings import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    TEIEmbeddingProvider,
)
from app.providers.llm import AnthropicProvider, FakeLLMProvider, LLMProvider
from app.providers.scanner import ClamAVScanner, DisabledScanner, MalwareScanner
from app.providers.storage import LocalStorage, StorageBackend


@dataclass(frozen=True)
class Providers:
    storage: StorageBackend
    cipher: EnvelopeCipher
    scanner: MalwareScanner
    embedder: EmbeddingProvider
    llm: LLMProvider


def build_providers(settings: Settings) -> Providers:
    master_key = base64.b64decode(settings.storage_master_key.get_secret_value())
    embedder: EmbeddingProvider = (
        TEIEmbeddingProvider(settings.embedding_url, settings.embedding_model)
        if settings.embedding_provider == EmbeddingProviderName.HTTP
        else FakeEmbeddingProvider()
    )
    llm: LLMProvider = (
        AnthropicProvider(
            settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None,
            settings.llm_timeout_seconds,
        )
        if settings.llm_provider == LLMProviderName.ANTHROPIC
        else FakeLLMProvider()
    )
    scanner: MalwareScanner = (
        ClamAVScanner(settings.clamav_host, settings.clamav_port)
        if settings.clamav_enabled
        else DisabledScanner()
    )
    return Providers(
        storage=LocalStorage(settings.storage_path),
        cipher=EnvelopeCipher(master_key),
        scanner=scanner,
        embedder=embedder,
        llm=llm,
    )


_providers: Providers | None = None


def init_providers(settings: Settings, **overrides: Any) -> Providers:
    global _providers
    _providers = replace(build_providers(settings), **overrides)
    return _providers


def get_providers() -> Providers:
    if _providers is None:
        raise RuntimeError("Providers not initialised")
    return _providers


async def close_providers() -> None:
    if _providers is None:
        return
    for component in (_providers.embedder, _providers.llm):
        close = getattr(component, "aclose", None)
        if close is not None:
            await close()
