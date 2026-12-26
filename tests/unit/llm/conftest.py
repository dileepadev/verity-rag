"""Shared fixtures: a fake provider behind `httpx2.MockTransport`, so no test uses the network."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from verity_rag.config import CacheConfig, LLMConfig, RoleConfig
from verity_rag.llm import LLMClient

BASE_URL = "https://llm.test/v1"

Handler = Callable[[httpx2.Request], httpx2.Response]


class FakeProvider:
    """Answers each request with the next queued response and records the requests."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.responses: list[httpx2.Response] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        return self.responses.pop(0)

    def reply(
        self, text: str = "Answer [S1].", finish_reason: str = "stop", usage: bool = True
    ) -> None:
        body: dict[str, Any] = {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 0,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": finish_reason,
                }
            ],
        }
        if usage:
            body["usage"] = {
                "prompt_tokens": 100,
                "completion_tokens": 20,
                "total_tokens": 120,
                "completion_tokens_details": {"reasoning_tokens": 5},
            }
        self.responses.append(httpx2.Response(200, json=body))

    def reply_tool_call(self, name: str, arguments: str) -> None:
        self.reply("", finish_reason="tool_calls")
        body = json.loads(self.responses.pop().content)
        body["choices"][0]["message"] = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call-1",
                    "type": "function",
                    "function": {"name": name, "arguments": arguments},
                }
            ],
        }
        self.responses.append(httpx2.Response(200, json=body))

    def reply_stream(
        self, pieces: list[str], finish_reason: str | None = "stop", usage_field: str = "usage"
    ) -> None:
        """An SSE stream; the usage chunk comes last, as with `include_usage` (none if "none")."""
        chunks: list[dict[str, Any]] = []
        for index, piece in enumerate(pieces):
            last = index == len(pieces) - 1
            chunks.append(
                {
                    "id": "chatcmpl-1",
                    "object": "chat.completion.chunk",
                    "created": 0,
                    "model": "test-model",
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": piece},
                            "finish_reason": finish_reason if last else None,
                        }
                    ],
                }
            )
        usage = {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60}
        final: dict[str, Any] = {
            "id": "chatcmpl-1",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "test-model",
            "choices": [],
        }
        if usage_field == "usage":
            final["usage"] = usage
        chunks.append(final)
        body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
        self.responses.append(
            httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=body)
        )

    def rate_limited(self, retry_after_ms: str = "1") -> None:
        self.responses.append(
            httpx2.Response(
                429,
                headers={"retry-after-ms": retry_after_ms},
                json={"error": {"message": "Rate limit reached", "type": "tokens"}},
            )
        )


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


def make_config(cache_dir: Path, *, cache_enabled: bool = True, max_retries: int = 2) -> LLMConfig:
    return LLMConfig(
        base_url=BASE_URL,
        api_key_env="VERITY_TEST_LLM_KEY",
        timeout_s=5,
        max_retries=max_retries,
        cache=CacheConfig(enabled=cache_enabled, dir=cache_dir),
        roles={
            "generator": RoleConfig(
                model="test/generator",
                reasoning_effort="medium",
                temperature=0.0,
                max_completion_tokens=256,
            ),
            "small": RoleConfig(model="test/small"),
        },
    )


@pytest.fixture
def make_client(tmp_path: Path, provider: FakeProvider) -> Callable[..., LLMClient]:
    def build(**config_overrides: Any) -> LLMClient:
        config = make_config(tmp_path / "cache", **config_overrides)
        http_client = httpx2.Client(transport=httpx2.MockTransport(provider))
        return LLMClient(config, api_key="test-key", http_client=http_client)

    return build
