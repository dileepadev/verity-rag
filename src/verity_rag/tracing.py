"""OpenTelemetry traces: one per request, one span per stage (docs/design.md §8.11, §13).

Nothing is recorded or sent until `setup_tracing` finds `OTEL_EXPORTER_OTLP_ENDPOINT`, so
evals, tests and local runs trace nothing. Spans never hold text that people or models
wrote, or error messages, which can quote it: Langfuse's free plan hides old traces but
keeps them, so the 30-day limit (§15.1) could not be kept there. The redacted question and
answer are in Postgres, under the same trace ID.
"""

import logging
import os
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from importlib.metadata import version
from typing import Literal

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
from opentelemetry.trace import Span, Status, StatusCode
from opentelemetry.util.types import AttributeValue

logger = logging.getLogger(__name__)

ENDPOINT_ENV = "OTEL_EXPORTER_OTLP_ENDPOINT"
REQUEST = "verity_rag.request"
# Langfuse filters and charts only on metadata it finds under this prefix.
METADATA = "langfuse.observation.metadata."
# What a step is, for Langfuse's filters and graph; without one it is a plain span.
OBSERVATION_TYPE = "langfuse.observation.type"
ObservationType = Literal["retriever", "agent", "guardrail", "evaluator"]

_tracer = trace.get_tracer("verity_rag")  # follows the provider that setup_tracing sets


def setup_tracing(exporter: SpanExporter | None = None) -> TracerProvider | None:
    """Send traces to the configured OTLP endpoint; None when there isn't one. The
    exporter reads the standard `OTEL_EXPORTER_OTLP_*` variables, headers included."""
    if exporter is None:
        if not os.environ.get(ENDPOINT_ENV, "").strip():
            return None
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        exporter = OTLPSpanExporter()
    resource = Resource.create(
        {"service.name": "verity-rag-api", "service.version": version("verity-rag")}
    )
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return provider


def flush(timeout_ms: int = 2000) -> None:
    """Send what is waiting. Cloud Run stops the CPU between requests, so the background
    exporter can't be relied on there."""
    provider = trace.get_tracer_provider()
    if isinstance(provider, TracerProvider):
        provider.force_flush(timeout_ms)


@contextmanager
def stage(
    name: str, kind: ObservationType | None = None, **attributes: AttributeValue
) -> Iterator[Span]:
    """A span around a stage; it becomes the parent of the spans inside. An exception
    marks it as failed with the exception's type only: messages can quote user text."""
    if kind is not None:
        attributes[OBSERVATION_TYPE] = kind
    with _tracer.start_as_current_span(
        name, attributes=attributes, record_exception=False, set_status_on_exception=False
    ) as span:
        try:
            yield span
        except Exception as error:
            fail(span, error)
            raise


def fail(span: Span, error: Exception) -> None:
    span.set_status(Status(StatusCode.ERROR, type(error).__name__))


def start(name: str) -> Span:
    """A span that outlives the current call, e.g. while an answer streams. The caller
    ends it."""
    return _tracer.start_span(name)


@contextmanager
def inside(span: Span) -> Iterator[None]:
    """Make the span the parent of what happens in this block, without ending it."""
    with trace.use_span(span, record_exception=False, set_status_on_exception=False):
        yield


def within[T](span: Span, items: Iterable[T]) -> Iterator[T]:
    """Iterate with the span as the parent of whatever each step does. The parent is set
    per step, because the server may run each one in another thread."""
    iterator = iter(items)
    while True:
        with inside(span):
            try:
                item = next(iterator)
            except StopIteration:
                return
        yield item


def set_metadata(span: Span, **values: AttributeValue | None) -> None:
    """Fields to filter and chart by; None is left out."""
    for key, value in values.items():
        if value is not None:
            span.set_attribute(METADATA + key, value)


def trace_id(span: Span) -> str:
    """The span's trace ID, or a random one when tracing is off."""
    context = span.get_span_context()
    return trace.format_trace_id(context.trace_id) if context.is_valid else uuid.uuid4().hex


def current_trace_id() -> str | None:
    """The trace being recorded in this thread, if any."""
    context = trace.get_current_span().get_span_context()
    return trace.format_trace_id(context.trace_id) if context.is_valid else None
