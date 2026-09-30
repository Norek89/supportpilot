"""Language model access behind ``LLMProvider`` (ADR 0003).

The provider only turns a prompt into text. What goes into the prompt, and whether an answer
is shown at all, is decided by the RAG service.
"""

import re
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class LLMRequest:
    model: str
    system: str
    user: str


@dataclass(frozen=True, slots=True)
class LLMResponse:
    text: str
    model: str
    refused: bool
    truncated: bool
    input_tokens: int = 0
    output_tokens: int = 0


class LLMUnavailable(Exception):
    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


class LLMProvider(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...


# Per-model request settings. Support answers are short; Sonnet 5.5 thinks adaptively, so it
# gets headroom for thinking and a low effort level (chat workload).
_MODEL_PARAMS: dict[str, dict[str, Any]] = {
    "claude-haiku-4-5": {"max_tokens": 1024},
    "claude-sonnet-5-5": {"max_tokens": 4096, "output_config": {"effort": "low"}},
}


class AnthropicProvider:
    def __init__(self, api_key: str | None, timeout: float) -> None:
        # api_key=None lets the SDK resolve credentials from the environment.
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=2)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        params = _MODEL_PARAMS.get(request.model, {"max_tokens": 1024})
        try:
            message = await self._client.messages.create(
                model=request.model,
                system=request.system,
                messages=[{"role": "user", "content": request.user}],
                **params,
            )
        except anthropic.RateLimitError as exc:
            raise LLMUnavailable("rate_limited") from exc
        except anthropic.AuthenticationError as exc:
            log.error("llm_authentication_failed")
            raise LLMUnavailable("authentication") from exc
        except anthropic.APIStatusError as exc:
            log.warning("llm_api_error", status_code=exc.status_code, request_id=exc.request_id)
            raise LLMUnavailable(f"status_{exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailable("connection") from exc

        text = "".join(block.text for block in message.content if block.type == "text")
        return LLMResponse(
            text=text,
            model=message.model,
            refused=message.stop_reason == "refusal",
            truncated=message.stop_reason == "max_tokens",
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
        )

    async def aclose(self) -> None:
        await self._client.close()


_FIRST_SOURCE = re.compile(r"<source[^>]*>\s*(.*?)\s*</source>", re.DOTALL)


@dataclass
class FakeLLMProvider:
    """Deterministic stand-in for tests and CI: answers with the first context passage."""

    reply: str | None = None
    refuse: bool = False
    fail: bool = False
    requests: list[LLMRequest] = field(default_factory=list)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if self.fail:
            raise LLMUnavailable("connection")
        if self.reply is not None:
            text = self.reply
        else:
            match = _FIRST_SOURCE.search(request.user)
            text = f"Laut unseren Unterlagen: {match.group(1)[:400]}" if match else "NO_ANSWER"
        return LLMResponse(text=text, model="fake", refused=self.refuse, truncated=False)
