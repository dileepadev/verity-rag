"""Eval metrics (docs/design.md §12.2): pure functions over per-question results.

Retrieval metrics use `hits`: for each ranked chunk, the indexes of the gold
evidence items it contains. A chunk contains an evidence item when it comes from
the same document, its pages include the evidence page, and the quote matches its
text (the `check-golden` rule).
"""

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from verity_rag.evals.golden import Evidence, quote_score

Verdict = Literal["yes", "partial", "no"]


class ChunkLike(Protocol):
    """The parts of a retrieved chunk that evidence matching reads."""

    @property
    def source_id(self) -> str: ...
    @property
    def page_start(self) -> int: ...
    @property
    def page_end(self) -> int: ...
    @property
    def content(self) -> str: ...


@dataclass(frozen=True, slots=True)
class Interval:
    """A point estimate with its bootstrap interval; `None` when undefined."""

    value: float | None
    low: float | None
    high: float | None
    n: int


def evidence_hits(chunk: ChunkLike, evidence: Sequence[Evidence], threshold: float) -> list[int]:
    """Indexes of the evidence items this chunk contains."""
    return [
        index
        for index, item in enumerate(evidence)
        if item.document == chunk.source_id
        and chunk.page_start <= item.page <= chunk.page_end
        and quote_score(item.quote, chunk.content) >= threshold
    ]


def recall_at(hits: Sequence[Sequence[int]], evidence_count: int, k: int) -> float:
    """Share of the evidence items found in the top `k` chunks."""
    found = {index for ranked in hits[:k] for index in ranked}
    return len(found) / evidence_count


def reciprocal_rank(hits: Sequence[Sequence[int]], k: int) -> float:
    """1 / rank of the first chunk with any evidence in the top `k`, else 0."""
    for rank, ranked in enumerate(hits[:k], start=1):
        if ranked:
            return 1 / rank
    return 0.0


def ndcg_at(hits: Sequence[Sequence[int]], evidence_count: int, k: int) -> float:
    """Binary nDCG@k. A chunk gains 1 only for evidence not found higher up, so
    several chunks with the same quote can't push the score above 1."""
    seen: set[int] = set()
    dcg = 0.0
    for rank, ranked in enumerate(hits[:k], start=1):
        new = set(ranked) - seen
        if new:
            dcg += 1 / math.log2(rank + 1)
            seen |= new
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(evidence_count, k) + 1))
    return dcg / ideal


def first_evidence_rank(hits: Sequence[Sequence[int]]) -> int | None:
    """Rank of the first chunk with any evidence, or `None` if none was retrieved."""
    return next((rank for rank, ranked in enumerate(hits, start=1) if ranked), None)


def abstention_precision(answerable: Sequence[bool], abstained: Sequence[bool]) -> float | None:
    """Of the questions the system declined, the share that had no answer."""
    declined = [not ok for ok, out in zip(answerable, abstained, strict=True) if out]
    return sum(declined) / len(declined) if declined else None


def abstention_recall(answerable: Sequence[bool], abstained: Sequence[bool]) -> float | None:
    """Of the questions with no answer, the share the system declined."""
    unanswerable = [out for ok, out in zip(answerable, abstained, strict=True) if not ok]
    return sum(unanswerable) / len(unanswerable) if unanswerable else None


def false_refusal_rate(answerable: Sequence[bool], abstained: Sequence[bool]) -> float | None:
    """Of the questions with an answer, the share the system declined."""
    refused = [out for ok, out in zip(answerable, abstained, strict=True) if ok]
    return sum(refused) / len(refused) if refused else None


def f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def verdict_score(verdict: Verdict, partial_credit: float) -> float:
    return {"yes": 1.0, "partial": partial_credit, "no": 0.0}[verdict]


def mean(values: Sequence[float]) -> float | None:
    return sum(values) / len(values) if values else None


def percentile(values: Sequence[float], q: float) -> float | None:
    """Linear-interpolated percentile, `q` from 0 to 100."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    lower = math.floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def bootstrap[T](
    items: Sequence[T],
    statistic: Callable[[Sequence[T]], float | None],
    resamples: int,
    confidence: float,
    seed: int,
) -> Interval:
    """The statistic on `items` with a percentile bootstrap interval, resampling
    items with replacement. Resamples where the statistic is undefined are skipped."""
    value = statistic(items)
    if value is None:
        return Interval(None, None, None, len(items))
    rng = random.Random(seed)
    estimates = [
        estimate
        for _ in range(resamples)
        if (estimate := statistic(rng.choices(items, k=len(items)))) is not None
    ]
    tail = (1 - confidence) / 2 * 100
    return Interval(
        value, percentile(estimates, tail), percentile(estimates, 100 - tail), len(items)
    )
