"""One question to a stream of events: `meta`, `token`…, `verification`, `done` or
`error` (docs/design.md §10).

Search-only mode returns the passages without an answer: when generation is switched
off, and when the LLM fails before it wrote anything (§8.8, §18).
"""

import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import openai

from verity_rag.api.engine import Engine, Found
from verity_rag.api.schemas import (
    DoneEvent,
    ErrorEvent,
    Event,
    MetaEvent,
    SearchOnlyReason,
    SentenceOut,
    SourceOut,
    TokenEvent,
    UsageOut,
    VerificationEvent,
    Verified,
)
from verity_rag.generation.pipeline import Response, Sources, Token
from verity_rag.llm import LLMError
from verity_rag.verification.verifier import Verification

logger = logging.getLogger(__name__)

_WORST_FIRST: tuple[Verified, ...] = ("unsupported", "partial", "unchecked", "supported")


@dataclass(slots=True)
class Request:
    """A question being answered."""

    trace_id: str
    question: str
    found: Found
    started: float  # time.perf_counter() when the request arrived
    first_token_at: float | None = None
    sources: list[SourceOut] = field(default_factory=list)

    def elapsed_ms(self, until: float | None = None) -> int:
        return round(((until or time.perf_counter()) - self.started) * 1000)


def answer_events(
    engine: Engine, request: Request, search_only: SearchOnlyReason | None = None
) -> Iterator[Event]:
    """The events for one question. It always ends with `done` or `error`."""
    if search_only is not None:
        yield from _search_only(engine, request, search_only)
        return
    deadline = request.started + engine.settings.api.request_timeout_s
    try:
        for event in engine.answer(request.question, request.found):
            yield from _events(engine, request, event)
            if not isinstance(event, Response) and time.perf_counter() > deadline:
                yield ErrorEvent(code="timeout", message="The answer took too long. Try again.")
                return
    except (openai.OpenAIError, LLMError) as error:
        logger.warning("LLM unavailable: %s", type(error).__name__)
        if request.first_token_at is None:
            yield from _search_only(engine, request, "llm_unavailable")
        else:
            yield ErrorEvent(code="internal", message="The answer was interrupted. Try again.")
    except Exception:
        logger.exception("Answering failed")
        yield ErrorEvent(code="internal", message="Something went wrong. Try again.")


def _events(engine: Engine, request: Request, event: Sources | Token | Response) -> Iterator[Event]:
    if isinstance(event, Sources):
        request.sources = engine.sources(event.chunks)
        yield MetaEvent(
            trace_id=request.trace_id,
            mode="answer",
            reason=None,
            sources=request.sources,
            degraded=request.found.degraded,
        )
    elif isinstance(event, Token):
        if request.first_token_at is None:
            request.first_token_at = time.perf_counter()
        yield TokenEvent(text=event.text)
    else:
        sentences = sentence_checks(event.verification)
        if sentences:
            yield VerificationEvent(sentences=sentences)
        yield _done(engine, request, event, sentences)


def _done(
    engine: Engine, request: Request, response: Response, sentences: list[SentenceOut]
) -> DoneEvent:
    first = request.first_token_at
    return DoneEvent(
        trace_id=request.trace_id,
        mode="answer",
        reason=None,
        abstained=response.abstained,
        gate=response.gate,
        answer=None if response.abstained else response.text,
        sentences=[] if response.abstained else sentences,
        sources=request.sources,
        closest=_closest(engine, request) if response.abstained else [],
        usage=usage(response),
        latency_ms=request.elapsed_ms(),
        ttft_ms=None if first is None else request.elapsed_ms(first),
    )


def _search_only(engine: Engine, request: Request, reason: SearchOnlyReason) -> Iterator[Event]:
    passages = engine.sources(request.found.chunks)
    yield MetaEvent(
        trace_id=request.trace_id,
        mode="search_only",
        reason=reason,
        sources=passages,
        degraded=request.found.degraded,
    )
    yield DoneEvent(
        trace_id=request.trace_id,
        mode="search_only",
        reason=reason,
        abstained=False,
        gate=None,
        answer=None,
        sentences=[],
        sources=passages,
        closest=passages[: engine.settings.api.closest_sections],
        usage=None,
        latency_ms=request.elapsed_ms(),
        ttft_ms=None,
    )


def _closest(engine: Engine, request: Request) -> list[SourceOut]:
    return engine.sources(request.found.chunks[: engine.settings.api.closest_sections])


def sentence_checks(verification: Verification | None) -> list[SentenceOut]:
    """Each cited sentence once, with its sources and its worst check."""
    if verification is None:
        return []
    found: dict[str, tuple[list[str], list[Verified]]] = {}
    for pair, check in zip(verification.pairs, verification.checks, strict=True):
        labels, checks = found.setdefault(pair.sentence, ([], []))
        labels.append(pair.label)
        checks.append(check or "unchecked")
    return [
        SentenceOut(text=text, citations=labels, verified=min(checks, key=_WORST_FIRST.index))
        for text, (labels, checks) in found.items()
    ]


def usage(response: Response) -> UsageOut | None:
    """The generator's and the verifier's tokens together."""
    completions = [
        response.answer.completion if response.answer else None,
        response.verification.completion if response.verification else None,
    ]
    used = [each.usage for each in completions if each is not None and each.usage is not None]
    if not used:
        return None
    return UsageOut(
        input_tokens=sum(each.input_tokens for each in used),
        output_tokens=sum(each.output_tokens for each in used),
    )
