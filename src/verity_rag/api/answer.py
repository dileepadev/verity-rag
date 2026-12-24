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
    ModelsOut,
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
class Question:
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
    engine: Engine, asked: Question, search_only: SearchOnlyReason | None = None
) -> Iterator[Event]:
    """The events for one question. It always ends with `done` or `error`."""
    if search_only is not None:
        yield from _search_only(engine, asked, search_only)
        return
    deadline = asked.started + engine.settings.api.request_timeout_s
    try:
        for event in engine.answer(asked.question, asked.found):
            yield from _events(engine, asked, event)
            if not isinstance(event, Response) and time.perf_counter() > deadline:
                yield ErrorEvent(code="timeout", message="The answer took too long. Try again.")
                return
    except (openai.OpenAIError, LLMError) as error:
        logger.warning("LLM unavailable: %s", type(error).__name__)
        if asked.first_token_at is None:
            yield from _search_only(engine, asked, "llm_unavailable")
        else:
            yield ErrorEvent(code="internal", message="The answer was interrupted. Try again.")
    except Exception:
        logger.exception("Answering failed")
        yield ErrorEvent(code="internal", message="Something went wrong. Try again.")


def _events(engine: Engine, asked: Question, event: Sources | Token | Response) -> Iterator[Event]:
    if isinstance(event, Sources):
        asked.sources = engine.sources(event.chunks)
        yield MetaEvent(
            trace_id=asked.trace_id,
            mode="answer",
            reason=None,
            sources=asked.sources,
            degraded=asked.found.degraded,
        )
    elif isinstance(event, Token):
        if asked.first_token_at is None:
            asked.first_token_at = time.perf_counter()
        yield TokenEvent(text=event.text)
    else:
        sentences = sentence_checks(event.verification)
        if sentences:
            yield VerificationEvent(sentences=sentences)
        yield _done(engine, asked, event, sentences)


def _done(
    engine: Engine, asked: Question, response: Response, sentences: list[SentenceOut]
) -> DoneEvent:
    first = asked.first_token_at
    return DoneEvent(
        trace_id=asked.trace_id,
        mode="answer",
        reason=None,
        abstained=response.abstained,
        gate=response.gate,
        answer=None if response.abstained else response.text,
        sentences=[] if response.abstained else sentences,
        sources=asked.sources,
        closest=_closest(engine, asked) if response.abstained else [],
        models=models(engine, asked.found, response),
        usage=usage(response),
        latency_ms=asked.elapsed_ms(),
        ttft_ms=None if first is None else asked.elapsed_ms(first),
    )


def _search_only(engine: Engine, asked: Question, reason: SearchOnlyReason) -> Iterator[Event]:
    passages = engine.sources(asked.found.chunks)
    yield MetaEvent(
        trace_id=asked.trace_id,
        mode="search_only",
        reason=reason,
        sources=passages,
        degraded=asked.found.degraded,
    )
    yield DoneEvent(
        trace_id=asked.trace_id,
        mode="search_only",
        reason=reason,
        abstained=False,
        gate=None,
        answer=None,
        sentences=[],
        sources=passages,
        closest=passages[: engine.settings.api.closest_sections],
        models=models(engine, asked.found),
        usage=None,
        latency_ms=asked.elapsed_ms(),
        ttft_ms=None,
    )


def _closest(engine: Engine, asked: Question) -> list[SourceOut]:
    return engine.sources(asked.found.chunks[: engine.settings.api.closest_sections])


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


def models(engine: Engine, found: Found, response: Response | None = None) -> ModelsOut:
    """What the reader is told about how the response was made. The LLMs are the ones
    that replied, so a refusal before the first LLM call names none."""
    settings = engine.settings
    reranked = settings.rerank.enabled and "rerank" not in found.degraded
    answer = response.answer if response else None
    verification = response.verification if response else None
    checked = verification.completion if verification else None
    return ModelsOut(
        embedding=settings.embedding.model,
        reranker=settings.rerank.model if reranked else None,
        generator=answer.completion.model if answer else None,
        verifier=checked.model if checked else None,
    )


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
