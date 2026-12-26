from collections.abc import Callable
from pathlib import Path

import openai
import pytest
from conftest import FakeProvider, make_config

from verity_rag.llm import (
    Completion,
    LLMClient,
    LLMError,
    MissingAPIKeyError,
    ToolCall,
    TruncatedOutputError,
    UnknownRoleError,
    Usage,
)

MESSAGES: list[openai.types.chat.ChatCompletionMessageParam] = [
    {"role": "system", "content": "Answer only from the sources."},
    {"role": "user", "content": "What is the EPF retirement age?"},
]

ClientFactory = Callable[..., LLMClient]


def test_sends_the_role_settings_from_config(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply()

    make_client().complete("generator", MESSAGES)

    sent = provider.requests[0]
    assert sent["model"] == "test/generator"
    assert sent["reasoning_effort"] == "medium"
    assert sent["temperature"] == 0.0
    assert sent["max_completion_tokens"] == 256
    assert sent["messages"] == MESSAGES


def test_omits_unset_optional_params(make_client: ClientFactory, provider: FakeProvider) -> None:
    provider.reply()

    make_client().complete("small", MESSAGES)

    sent = provider.requests[0]
    assert sent["model"] == "test/small"
    assert "reasoning_effort" not in sent
    assert "max_completion_tokens" not in sent


def test_counts_tokens_from_the_response_usage(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply(text="Age 55 [S1].")

    completion = make_client().complete("generator", MESSAGES)

    assert completion.text == "Age 55 [S1]."
    assert completion.finish_reason == "stop"
    assert completion.usage == Usage(input_tokens=100, output_tokens=20, reasoning_tokens=5)
    assert completion.usage.total_tokens == 120
    assert completion.cached is False


def test_missing_usage_is_none_not_estimated(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply(usage=False)

    assert make_client().complete("generator", MESSAGES).usage is None


def test_second_identical_call_is_served_from_the_cache(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply()
    client = make_client()

    first = client.complete("generator", MESSAGES)
    second = client.complete("generator", MESSAGES)

    assert len(provider.requests) == 1
    assert second.cached is True
    assert second.text == first.text
    assert second.usage == first.usage  # the original call's usage is kept


def test_cache_disabled_calls_the_provider_every_time(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply()
    provider.reply()
    client = make_client(cache_enabled=False)

    client.complete("generator", MESSAGES)
    second = client.complete("generator", MESSAGES)

    assert len(provider.requests) == 2
    assert second.cached is False


def test_different_role_is_a_cache_miss(make_client: ClientFactory, provider: FakeProvider) -> None:
    provider.reply()
    provider.reply()
    client = make_client()

    client.complete("generator", MESSAGES)
    client.complete("small", MESSAGES)

    assert len(provider.requests) == 2


TOOL: openai.types.chat.ChatCompletionToolUnionParam = {
    "type": "function",
    "function": {"name": "search", "parameters": {"type": "object", "properties": {}}},
}


def test_tool_calls_are_returned_and_cached(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply_tool_call("search", '{"query": "gratuity"}')
    client = make_client()

    first = client.complete("small", MESSAGES, [TOOL])
    second = client.complete("small", MESSAGES, [TOOL])

    assert first.tool_calls == (ToolCall("call-1", "search", '{"query": "gratuity"}'),)
    assert first.text == ""
    assert (second.tool_calls, second.cached) == (first.tool_calls, True)
    assert provider.requests[0]["tools"] == [TOOL]


def test_a_call_without_tools_keeps_its_cache_entry(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply("plain")
    provider.reply("with tools")
    client = make_client()

    assert client.complete("small", MESSAGES).text == "plain"
    assert client.complete("small", MESSAGES, [TOOL]).text == "with tools"
    assert client.complete("small", MESSAGES).text == "plain"
    assert "tools" not in provider.requests[0]


def test_length_finish_reason_raises_and_is_not_cached(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply(text="Age 5", finish_reason="length")
    provider.reply(text="Age 55 [S1].")
    client = make_client()

    with pytest.raises(TruncatedOutputError) as error:
        client.complete("generator", MESSAGES)
    assert error.value.text == "Age 5"
    assert error.value.usage is not None

    assert client.complete("generator", MESSAGES).cached is False
    assert len(provider.requests) == 2


def test_rate_limit_is_retried_honoring_retry_after(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.rate_limited(retry_after_ms="1")
    provider.reply()

    completion = make_client().complete("generator", MESSAGES)

    assert completion.text == "Answer [S1]."
    assert len(provider.requests) == 2


def test_rate_limit_is_raised_when_retries_run_out(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.rate_limited()

    with pytest.raises(openai.RateLimitError):
        make_client(max_retries=0).complete("generator", MESSAGES)


def test_unknown_role_raises(make_client: ClientFactory) -> None:
    with pytest.raises(UnknownRoleError):
        make_client().complete("judge", MESSAGES)


def test_missing_api_key_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = make_config(tmp_path)
    monkeypatch.delenv(config.api_key_env, raising=False)

    with pytest.raises(MissingAPIKeyError, match=config.api_key_env):
        LLMClient(config)


def test_api_key_is_read_from_the_configured_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = make_config(tmp_path)
    monkeypatch.setenv(config.api_key_env, "from-env")

    LLMClient(config)  # does not raise


def test_stream_yields_pieces_then_the_completion(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply_stream(["Age ", "55 ", "[S1]."])

    items = list(make_client().stream("generator", MESSAGES))

    assert items[:-1] == ["Age ", "55 ", "[S1]."]
    final = items[-1]
    assert isinstance(final, Completion)
    assert final.text == "Age 55 [S1]."
    assert final.usage == Usage(input_tokens=50, output_tokens=10)
    sent = provider.requests[0]
    assert sent["stream"] is True
    assert sent["stream_options"] == {"include_usage": True}


def test_stream_without_usage_gives_none(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply_stream(["Hi"], usage_field="none")

    final = list(make_client().stream("generator", MESSAGES))[-1]

    assert isinstance(final, Completion)
    assert final.usage is None


def test_stream_is_cached_and_replayed_as_one_piece(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply_stream(["Age ", "55."])
    client = make_client()

    list(client.stream("generator", MESSAGES))
    replay = list(client.stream("generator", MESSAGES))

    assert len(provider.requests) == 1
    assert replay[0] == "Age 55."
    final = replay[-1]
    assert isinstance(final, Completion)
    assert final.cached is True


def test_stream_shares_the_cache_with_complete(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply_stream(["Age ", "55."])
    client = make_client()

    list(client.stream("generator", MESSAGES))
    completion = client.complete("generator", MESSAGES)

    assert completion.cached is True
    assert completion.text == "Age 55."


def test_stream_cut_at_length_raises(make_client: ClientFactory, provider: FakeProvider) -> None:
    provider.reply_stream(["Age "], finish_reason="length")

    with pytest.raises(TruncatedOutputError):
        list(make_client().stream("generator", MESSAGES))


def test_stream_without_finish_reason_raises(
    make_client: ClientFactory, provider: FakeProvider
) -> None:
    provider.reply_stream(["Age "], finish_reason=None)

    with pytest.raises(LLMError, match="finish_reason"):
        list(make_client().stream("generator", MESSAGES))
