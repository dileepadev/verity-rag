"""The gate 1 threshold sweep (docs/design.md §8.7, ablation E8).

From one dev run with the reranker on and gate 1 off, every (τ₁, τ₂) pair on a
grid over the reranker's score range is replayed without new LLM calls: a question
is declined if gate 1 would decline it (its best rerank score among the chunks sent
is below τ₁, or fewer than `min_passages` reach τ₂) or if the run declined it (gates
2 and 3). A retrieval-only run has no answers, so gate 1 is replayed alone over every
question: the false refusals it adds. The abstention precision, recall and
false-refusal rate of each pair give the PR curve. The maintainer chooses the
operating point; the candidates listed are the pairs that keep false refusals within
the limit, best F1 first.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from verity_rag.evals.metrics import (
    abstention_precision,
    abstention_recall,
    f1,
    false_refusal_rate,
)
from verity_rag.evals.run import QuestionResult


@dataclass(frozen=True, slots=True)
class Point:
    """Abstention quality with gate 1 at (τ₁, τ₂)."""

    top_score_min: float
    passage_score_min: float
    precision: float | None
    recall: float | None
    f1: float | None
    false_refusal: float | None
    declined: int


def score_range(results: Sequence[QuestionResult], top_k: int) -> tuple[float, float]:
    """0 to 1, or the lowest and highest rerank score when a model scores outside that."""
    scores = [score for result in results for score in _scores(result, top_k)]
    if all(0 <= score <= 1 for score in scores):
        return 0.0, 1.0
    return math.floor(min(scores)), math.ceil(max(scores))


def grid(step: float, low: float = 0.0, high: float = 1.0) -> list[float]:
    """From `low`, in equal steps of `step` times the range, to below `high`."""
    count = round(1 / step)
    return [round(low + index * step * (high - low), 6) for index in range(count)]


def sweep(
    results: Sequence[QuestionResult], thresholds: Sequence[float], min_passages: int, top_k: int
) -> list[Point]:
    """Every (τ₁, τ₂) pair with τ₂ ≤ τ₁, over the run's answered questions.

    A run with no answers (retrieval only) is swept over every question, gate 1 alone.
    """
    gate_1_alone = not any(result.generated for result in results)
    answered = list(results) if gate_1_alone else [r for r in results if r.generated]
    scores = [_scores(result, top_k) for result in answered]
    if not any(scores):
        raise ValueError("the run has no rerank scores: run it with the reranker on (E4 or later)")
    answerable = [result.answerable for result in answered]
    points = []
    for top in thresholds:
        for passage in (t for t in thresholds if t <= top):
            declined = [
                (result.abstained and not gate_1_alone)
                or not _passes(found, top, passage, min_passages)
                for result, found in zip(answered, scores, strict=True)
            ]
            precision = abstention_precision(answerable, declined)
            recall = abstention_recall(answerable, declined)
            points.append(
                Point(
                    top,
                    passage,
                    precision,
                    recall,
                    f1(precision, recall),
                    false_refusal_rate(answerable, declined),
                    sum(declined),
                )
            )
    return points


def candidates(points: Sequence[Point], max_false_refusal: float) -> list[Point]:
    """Points within the false-refusal limit, best F1 first, then the lower thresholds."""
    within = [
        point
        for point in points
        if point.false_refusal is not None and point.false_refusal <= max_false_refusal
    ]
    return sorted(within, key=lambda p: (-(p.f1 or 0.0), p.top_score_min, p.passage_score_min))


def _scores(result: QuestionResult, top_k: int) -> list[float]:
    return [c.rerank_score for c in result.retrieved[:top_k] if c.rerank_score is not None]


def _passes(scores: Sequence[float], top: float, passage: float, min_passages: int) -> bool:
    if not scores:
        return False
    return max(scores) >= top and sum(score >= passage for score in scores) >= min_passages


def render_sweep(
    points: Sequence[Point],
    run_id: str,
    max_false_refusal: float,
    chart: str,
    gate_1_alone: bool = False,
    shown: int = 15,
) -> str:
    """The sweep report: the baseline (gate 1 off), then the best candidates."""
    others = (
        "The run has no answers, so gate 1 is replayed alone over every question."
        if gate_1_alone
        else "Gates 2 and 3 are as the run had them."
    )
    best = candidates(points, max_false_refusal)
    off = points[0]  # the lowest thresholds, which every question passes
    lines = [
        "# Gate 1 threshold sweep (E8)",
        "",
        f"Run `{run_id}`, replayed for {len(points)} (τ₁, τ₂) pairs with no new LLM calls "
        "(docs/design.md §8.7). τ₁ is the lowest best rerank score that passes; τ₂ the "
        f"score enough sources must reach. {others}",
        "",
        f"![Abstention precision against recall]({chart})",
        "",
        f"Candidates keep false refusals at or below {max_false_refusal:.0%}, best F1 first. "
        "The operating point is the maintainer's choice.",
        "",
        "| τ₁ | τ₂ | Precision | Recall | F1 | False refusal | Declined |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        _row(off, " (off)"),
        *[_row(point) for point in best[:shown]],
    ]
    return "\n".join(lines) + "\n"


def _row(point: Point, note: str = "") -> str:
    values = [point.precision, point.recall, point.f1, point.false_refusal]
    cells = " | ".join("-" if value is None else f"{value:.2f}" for value in values)
    return (
        f"| {point.top_score_min:.2f}{note} | {point.passage_score_min:.2f} | {cells} | "
        f"{point.declined} |"
    )
