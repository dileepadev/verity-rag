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
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from verity_rag.config import AbstentionConfig, Settings
from verity_rag.generation.context import assemble
from verity_rag.generation.generator import Answer, CompletionClient, format_sources, generate
from verity_rag.retrieval.dense import RetrievedChunk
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
    top = list(chunks[: settings.retrieval.dense_top_k])
    marker = settings.generation.no_answer
    if settings.abstention.enabled and not confident(top, settings.abstention):
        return Response(marker, top, True, "retrieval", None, None)
    context = settings.context
    sources = assemble(top, context.budget_tokens, count_tokens) if context.assemble else top
    answer = generate(client, settings.generation, question, sources, root, context.assemble)
    if answer.abstained:
        return Response(answer.text, sources, True, "model", answer, None)
    if not settings.verification.enabled:
        return Response(answer.text, sources, False, None, answer, None)
    checked = verify(
        client,
        settings.verification,
        question,
        answer.text,
        format_sources(sources, context.assemble),
        root,
    )
    if checked.unsupported_share > settings.verification.max_unsupported:
        return Response(marker, sources, True, "verifier", answer, checked, draft=answer.text)
    return Response(answer.text, sources, False, None, answer, checked)


def confident(chunks: Sequence[RetrievedChunk], config: AbstentionConfig) -> bool:
    """Gate 1 passes: the best rerank score reaches τ₁ and enough chunks reach τ₂."""
    scores = [chunk.rerank_score for chunk in chunks if chunk.rerank_score is not None]
    if not scores:
        return False
    passing = sum(score >= config.passage_score_min for score in scores)
    return max(scores) >= config.top_score_min and passing >= config.min_passages
