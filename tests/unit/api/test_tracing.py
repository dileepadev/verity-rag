import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from api.fakes import engine
from verity_rag import tracing
from verity_rag.logs import JsonFormatter

QUESTION = {"question": "I am 853400937V. How many days of leave?"}
SUPPORTED = '{"P1": "supported"}'


@pytest.fixture
def spans(monkeypatch: pytest.MonkeyPatch) -> Iterator[InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(tracing, "_tracer", provider.get_tracer("test"))
    yield exporter
    provider.shutdown()


def attributes(span: ReadableSpan) -> dict[str, Any]:
    return dict(span.attributes or {})


def test_a_request_is_one_trace_with_a_span_per_stage(
    serve: Any, spans: InMemorySpanExporter
) -> None:
    response = serve(engine("Ten days [S1].", SUPPORTED)).post("/v1/ask", json=QUESTION)

    found = {span.name: span for span in spans.get_finished_spans()}
    root = found[tracing.REQUEST]
    assert root.parent is None
    assert {"guard", "assemble_context", "generate", "verify"} <= found.keys()
    for name in ("guard", "assemble_context", "generate", "verify"):
        parent = found[name].parent
        assert parent is not None and parent.span_id == root.context.span_id
    assert trace.format_trace_id(root.context.trace_id) in response.text


def test_the_request_span_has_the_outcome_and_no_text(
    serve: Any, spans: InMemorySpanExporter
) -> None:
    serve(engine("Ten days [S1].", SUPPORTED)).post("/v1/ask", json=QUESTION)

    root = next(s for s in spans.get_finished_spans() if s.name == tracing.REQUEST)
    values = attributes(root)
    assert values[tracing.METADATA + "mode"] == "answer"
    assert values[tracing.METADATA + "daily_limit_reached"] is False
    assert values[tracing.METADATA + "input_tokens"] > 0
    everything = " ".join(str(attributes(span)) for span in spans.get_finished_spans())
    assert "leave" not in everything
    assert "Ten days" not in everything


def test_the_daily_limit_shows_on_the_trace(serve: Any, spans: InMemorySpanExporter) -> None:
    built = engine()
    built.answers_left = 0
    serve(built).post("/v1/ask", json=QUESTION)

    root = next(s for s in spans.get_finished_spans() if s.name == tracing.REQUEST)
    assert attributes(root)[tracing.METADATA + "daily_limit_reached"] is True


def test_stages_carry_their_observation_type(serve: Any, spans: InMemorySpanExporter) -> None:
    serve(engine("Ten days [S1].", SUPPORTED)).post("/v1/ask", json=QUESTION)

    found = {span.name: attributes(span) for span in spans.get_finished_spans()}
    assert found["guard"][tracing.OBSERVATION_TYPE] == "guardrail"
    assert found["verify"][tracing.OBSERVATION_TYPE] == "evaluator"
    assert tracing.OBSERVATION_TYPE not in found["assemble_context"]


def test_the_web_framework_adds_no_spans_of_its_own(
    serve: Any, spans: InMemorySpanExporter, monkeypatch: pytest.MonkeyPatch
) -> None:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(spans))
    monkeypatch.setattr(trace, "_TRACER_PROVIDER", provider)  # as setup_tracing does
    client = serve(engine("Ten days [S1].", SUPPORTED))
    parent = {"traceparent": f"00-{'a' * 32}-{'b' * 16}-01"}  # a caller can't join traces

    client.get("/healthz")
    client.post("/v1/ask", json={"question": 5})
    client.post("/v1/ask", json=QUESTION, headers=parent)

    roots = [span for span in spans.get_finished_spans() if span.parent is None]
    assert [span.name for span in roots] == [tracing.REQUEST]
    assert not any(span.name.startswith(("GET", "POST")) for span in spans.get_finished_spans())


def test_a_failed_stage_keeps_only_the_error_type(spans: InMemorySpanExporter) -> None:
    with pytest.raises(ValueError, match="secret"), tracing.stage("rerank"):
        raise ValueError("secret question text")

    [span] = spans.get_finished_spans()
    assert span.status.description == "ValueError"
    assert not span.events


def test_tracing_is_off_without_an_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(tracing.ENDPOINT_ENV, raising=False)

    assert tracing.setup_tracing() is None
    assert len(tracing.trace_id(trace.INVALID_SPAN)) == 32


def test_json_logs_carry_the_trace_id(spans: InMemorySpanExporter) -> None:
    record = logging.LogRecord("api", logging.WARNING, "", 0, "limit %d", (30,), None)

    with tracing.stage("request") as span:
        line = json.loads(JsonFormatter().format(record))

    assert (line["severity"], line["message"]) == ("WARNING", "limit 30")
    assert line["trace_id"] == tracing.trace_id(span)
