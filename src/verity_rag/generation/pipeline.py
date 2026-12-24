"""From retrieved chunks to a response, through the three gates (docs/design.md §8.7):

1. Retrieval confidence, before generation: the best rerank score must reach τ₁,
   and at least `min_passages` of the chunks sent must reach τ₂, or the response
   is the no-answer marker without an LLM call.
2. Model abstention: the generator replies with the marker.
3. Support check, after generation: if the verifier finds more than
   `max_unsupported` of the (sentence, cited source) pairs unsupported, the answer
   is replaced with the marker; the replaced answer is kept as the draft.

Each gate is switched on in the config. Between gates 1 and 2, the chunks become
sources: as retrieved, or assembled (`context.assemble`, §8.5 step 7).

`respond` returns the finished response (evals, `make ask`); `stream_response` is the
same pipeline as events (the API). Gate 3 runs after streaming, so a streamed answer
can still be replaced: the last event, the `Response`, is what counts.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from verity_rag.config import AbstentionConfig, Settings
from verity_rag.generation.context import assemble
from verity_rag.generation.generator import (
    Answer,
    CompletionClient,
    StreamingClient,
    format_sources,
    generate,
    stream,
)
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.tracing import stage, start, within
from verity_rag.verification.verifier import Verification, verify

Gate = Literal["retrieval", "model", "verifier"]


@dataclass(frozen=True, slots=True)
class Response:
    """What the system replies, and how it got there."""

    text: str  # the answer, or the no-answer marker
    sources: list[RetrievedChunk]  # labelled S1, S2, ... in this order
    abstained: bool
    gate: Gate | None  # the gate that declined, if one did
    answer: Answer | None  # the generator's reply; None when gate 1 declined
    verification: Verification | None
    draft: str | None = None  # the answer gate 3 replaced


def respond(
    client: CompletionClient,
    settings: Settings,
    question: str,
    chunks: Sequence[RetrievedChunk],
    count_tokens: Callable[[str], int],
    root: Path = Path(),
) -> Response:
    """Answer from the top `retrieval.dense_top_k` chunks, or decline at a gate."""
    sources = _sources(settings, chunks, count_tokens)
    if isinstance(sources, Response):
        return sources
    dates = settings.context.assemble
    answer = generate(client, settings.generation, question, sources, root, dates)
    return _checked(client, settings, question, sources, answer, root)


@dataclass(frozen=True, slots=True)
class Sources:
    """The first event of a streamed response: what the answer will be written from."""

    chunks: list[RetrievedChunk]  # labelled S1, S2, ... in this order


@dataclass(frozen=True, slots=True)
class Token:
    """A piece of the answer's text."""

    text: str


def stream_response(
    client: StreamingClient,
    settings: Settings,
    question: str,
    chunks: Sequence[RetrievedChunk],
    count_tokens: Callable[[str], int],
    root: Path = Path(),
) -> Iterator[Sources | Token | Response]:
    """`respond` as events: the sources, the answer's text, then the response."""
    sources = _sources(settings, chunks, count_tokens)
    if isinstance(sources, Response):
        yield Sources(sources.sources)
        yield sources
        return
    yield Sources(sources)
    dates = settings.context.assemble
    pieces = stream(client, settings.generation, question, sources, root, dates)
    span = start("generate")
    answer: Answer | None = None
    try:
        for piece in within(span, pieces):
            if isinstance(piece, Answer):
                answer = piece
            else:
                yield Token(piece)
    finally:
        span.end()
    if answer is not None:
        yield _checked(client, settings, question, sources, answer, root)


def _sources(
    settings: Settings, chunks: Sequence[RetrievedChunk], count_tokens: Callable[[str], int]
) -> list[RetrievedChunk] | Response:
    """The generator's sources, or gate 1's refusal."""
    top = list(chunks[: settings.retrieval.dense_top_k])
    if settings.abstention.enabled and not confident(top, settings.abstention):
        return Response(settings.generation.no_answer, top, True, "retrieval", None, None)
    if settings.context.assemble:
        with stage("assemble_context"):
            return assemble(top, settings.context.budget_tokens, count_tokens)
    return top


def _checked(
    client: CompletionClient,
    settings: Settings,
    question: str,
    sources: list[RetrievedChunk],
    answer: Answer,
    root: Path,
) -> Response:
    """Gates 2 and 3 on the generator's reply."""
    if answer.abstained:
        return Response(answer.text, sources, True, "model", answer, None)
    if not settings.verification.enabled:
        return Response(answer.text, sources, False, None, answer, None)
    with stage("verify", "evaluator"):
        checked = verify(
            client,
            settings.verification,
            question,
            answer.text,
            format_sources(sources, settings.context.assemble),
            root,
        )
    if checked.unsupported_share > settings.verification.max_unsupported:
        marker = settings.generation.no_answer
        return Response(marker, sources, True, "verifier", answer, checked, draft=answer.text)
    return Response(answer.text, sources, False, None, answer, checked)


def confident(chunks: Sequence[RetrievedChunk], config: AbstentionConfig) -> bool:
    """Gate 1 passes: the best rerank score reaches τ₁ and enough chunks reach τ₂."""
    scores = [chunk.rerank_score for chunk in chunks if chunk.rerank_score is not None]
    if not scores:
        return False
    passing = sum(score >= config.passage_score_min for score in scores)
    return max(scores) >= config.top_score_min and passing >= config.min_passages
