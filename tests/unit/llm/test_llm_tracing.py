from collections.abc import Callable

import pytest
from conftest import FakeProvider
from openai.types.chat import ChatCompletionMessageParam
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from verity_rag import tracing
from verity_rag.llm import LLMClient

MESSAGES: list[ChatCompletionMessageParam] = [{"role": "user", "content": "private question"}]


TOKENS = {False: (100, 20), True: (50, 10)}  # what the fake provider reports


@pytest.mark.parametrize("streamed", [False, True])
def test_a_call_is_a_genai_span_without_its_messages(
    make_client: Callable[..., LLMClient],
    provider: FakeProvider,
    monkeypatch: pytest.MonkeyPatch,
    streamed: bool,
) -> None:
    spans = InMemorySpanExporter()
    traces = TracerProvider()
    traces.add_span_processor(SimpleSpanProcessor(spans))
    monkeypatch.setattr(tracing, "_tracer", traces.get_tracer("test"))
    client = make_client()

    if streamed:
        provider.reply_stream(["Ten ", "days"])
        list(client.stream("generator", MESSAGES))
    else:
        provider.reply("Ten days")
        client.complete("generator", MESSAGES)

    [span] = spans.get_finished_spans()
    values = dict(span.attributes or {})
    assert span.name == f"chat {values['gen_ai.request.model']}"
    usage = (values["gen_ai.usage.input_tokens"], values["gen_ai.usage.output_tokens"])
    assert usage == TOKENS[streamed]
    assert "private question" not in str(values)
    assert "Ten days" not in str(values)
