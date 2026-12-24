"""The one OpenAI-compatible LLM client (ADR-006): config-driven, cached, usage-tracked."""

import logging
import os
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx2
from openai import OpenAI, omit
from openai.types import CompletionUsage
from openai.types.chat import ChatCompletionMessageParam
from opentelemetry.trace import Span

from verity_rag.config import LLMConfig, RoleConfig
from verity_rag.llm.cache import CachedResponse, DiskCache, cache_key
from verity_rag.llm.usage import Usage
from verity_rag.tracing import start

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """An LLM call that can't be trusted or can't be made."""


class MissingAPIKeyError(LLMError):
    """The environment variable named by `api_key_env` is not set."""


class UnknownRoleError(LLMError):
    """The role is not in the config's `roles`."""


class TruncatedOutputError(LLMError):
    """The model stopped at the token limit (`finish_reason == "length"`); never cached."""

    def __init__(self, text: str, usage: Usage | None) -> None:
        super().__init__("LLM output was cut off at the token limit (finish_reason=length)")
        self.text = text
        self.usage = usage


@dataclass(frozen=True, slots=True)
class Completion:
    """A finished LLM answer. `usage` is the original call's usage, even on a cache hit."""

    role: str
    model: str
    text: str
    finish_reason: str
    usage: Usage | None
    cached: bool


class LLMClient:
    """Calls the configured provider for a role, through the disk cache."""

    def __init__(
        self,
        config: LLMConfig,
        *,
        api_key: str | None = None,
        http_client: httpx2.Client | None = None,
    ) -> None:
        key = api_key or os.environ.get(config.api_key_env)
        if not key:
            raise MissingAPIKeyError(f"Set {config.api_key_env} to the provider's API key")
        self._config = config
        self._sdk = OpenAI(
            api_key=key,
            base_url=config.base_url,
            timeout=config.timeout_s,
            max_retries=config.max_retries,
            http_client=http_client,
        )
        self._cache = DiskCache(config.cache.dir) if config.cache.enabled else None

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        """Return the whole answer at once."""
        settings, key = self._prepare(role, messages)
        cached = self._lookup(role, settings, key)
        if cached is not None:
            return cached
        started = time.perf_counter()
        span = self._start_span(role, settings)
        try:
            return self._complete(role, messages, settings, key, started, span)
        finally:
            span.end()

    def _complete(
        self,
        role: str,
        messages: Sequence[ChatCompletionMessageParam],
        settings: RoleConfig,
        key: str,
        started: float,
        span: Span,
    ) -> Completion:
        response = self._sdk.chat.completions.create(
            model=settings.model,
            messages=list(messages),
            temperature=settings.temperature,
            reasoning_effort=settings.reasoning_effort or omit,
            max_completion_tokens=settings.max_completion_tokens or omit,
        )
        choice = response.choices[0]
        usage = _usage(response.usage)
        text = choice.message.content or ""
        return self._finish(role, settings, key, text, choice.finish_reason, usage, started, span)

    def stream(
        self, role: str, messages: Sequence[ChatCompletionMessageParam]
    ) -> Iterator[str | Completion]:
        """Yield the answer's text pieces, then one `Completion` as the last item.

        A cache hit yields the stored text as a single piece.
        """
        settings, key = self._prepare(role, messages)
        cached = self._lookup(role, settings, key)
        if cached is not None:
            if cached.text:
                yield cached.text
            yield cached
            return
        span = self._start_span(role, settings)
        try:
            yield from self._stream(role, messages, settings, key, span)
        finally:
            span.end()

    def _stream(
        self,
        role: str,
        messages: Sequence[ChatCompletionMessageParam],
        settings: RoleConfig,
        key: str,
        span: Span,
    ) -> Iterator[str | Completion]:
        started = time.perf_counter()
        parts: list[str] = []
        finish_reason: str | None = None
        usage: Usage | None = None
        with self._sdk.chat.completions.create(
            model=settings.model,
            messages=list(messages),
            temperature=settings.temperature,
            reasoning_effort=settings.reasoning_effort or omit,
            max_completion_tokens=settings.max_completion_tokens or omit,
            stream=True,
            stream_options={"include_usage": True},
        ) as chunks:
            for chunk in chunks:
                usage = _usage(chunk.usage) or usage
                for choice in chunk.choices:
                    if choice.delta.content:
                        parts.append(choice.delta.content)
                        yield choice.delta.content
                    if choice.finish_reason is not None:
                        finish_reason = choice.finish_reason
        if finish_reason is None:
            raise LLMError("LLM stream ended without a finish_reason")
        yield self._finish(role, settings, key, "".join(parts), finish_reason, usage, started, span)

    def _start_span(self, role: str, settings: RoleConfig) -> Span:
        """A span with the OpenTelemetry GenAI attributes; never the messages. It is named
        after the role, so charts by name survive a change of model."""
        span = start(f"chat {role}")
        span.set_attributes(
            {
                "gen_ai.operation.name": "chat",
                "gen_ai.provider.name": urlparse(self._config.base_url).hostname or "",
                "gen_ai.request.model": settings.model,
            }
        )
        return span

    def _prepare(
        self, role: str, messages: Sequence[ChatCompletionMessageParam]
    ) -> tuple[RoleConfig, str]:
        settings = self._config.roles.get(role)
        if settings is None:
            raise UnknownRoleError(f"No LLM role {role!r} in the config")
        key = cache_key(
            {
                "base_url": self._config.base_url,
                "messages": list(messages),
                **settings.model_dump(),
            }
        )
        return settings, key

    def _lookup(self, role: str, settings: RoleConfig, key: str) -> Completion | None:
        if self._cache is None:
            return None
        hit = self._cache.get(key)
        if hit is None:
            return None
        completion = Completion(role, settings.model, hit.text, hit.finish_reason, hit.usage, True)
        _log_call(completion, seconds=0.0)
        return completion

    def _finish(
        self,
        role: str,
        settings: RoleConfig,
        key: str,
        text: str,
        finish_reason: str,
        usage: Usage | None,
        started: float,
        span: Span,
    ) -> Completion:
        span.set_attribute("gen_ai.response.finish_reasons", [finish_reason])
        if usage is None:
            logger.warning("LLM response for role %s has no usage; tokens not counted", role)
        else:
            span.set_attribute("gen_ai.usage.input_tokens", usage.input_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", usage.output_tokens)
        if finish_reason == "length":
            raise TruncatedOutputError(text, usage)
        if self._cache is not None:
            self._cache.put(key, CachedResponse(text, finish_reason, usage))
        completion = Completion(role, settings.model, text, finish_reason, usage, False)
        _log_call(completion, seconds=time.perf_counter() - started)
        return completion


def _usage(usage: CompletionUsage | None) -> Usage | None:
    return Usage.from_completion_usage(usage) if usage is not None else None


def _log_call(completion: Completion, *, seconds: float) -> None:
    """One line per call; never the prompt or the answer text."""
    usage = completion.usage
    new_tokens = 0 if completion.cached or usage is None else usage.total_tokens
    logger.info(
        "llm call role=%s model=%s cached=%s input_tokens=%s output_tokens=%s "
        "reasoning_tokens=%s new_tokens=%s seconds=%.2f",
        completion.role,
        completion.model,
        completion.cached,
        usage.input_tokens if usage else None,
        usage.output_tokens if usage else None,
        usage.reasoning_tokens if usage else None,
        new_tokens,
        seconds,
    )
