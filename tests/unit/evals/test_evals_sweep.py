from typing import Any

import pytest

from verity_rag.evals.charts import scatter_svg
from verity_rag.evals.run import QuestionResult, RetrievedRecord
from verity_rag.evals.sweep import candidates, grid, render_sweep, score_range, sweep


def result(
    item_id: str,
    answerable: bool,
    scores: list[float],
    abstained: bool = False,
    generated: bool = True,
) -> QuestionResult:
    retrieved = [
        RetrievedRecord(
            chunk_id=f"c{n}", source_id="act", page_start=1, page_end=1, distance=0.1,
            hits=[], rerank_score=score,
        )
        for n, score in enumerate(scores)
    ]  # fmt: skip
    values: dict[str, Any] = {
        "id": item_id, "category": "factoid", "answerable": answerable, "evidence_count": 1,
        "retrieved": retrieved, "retrieval_seconds": 0.1, "answer": "", "abstained": abstained,
        "generation_error": None, "generator": None, "verdict": None, "judge_notes": "",
        "judge_error": None, "judge": None, "generated": generated,
    }  # fmt: skip
    return QuestionResult.model_validate(values)


RESULTS = [
    result("q1", True, [0.9, 0.8]),
    result("q2", True, [0.6, 0.1]),
    result("q3", False, [0.3, 0.2]),
    result("q4", False, [0.9, 0.9], abstained=True),  # the model declined (gate 2)
]


def test_the_grid_runs_from_zero_below_one() -> None:
    assert grid(0.25) == [0.0, 0.25, 0.5, 0.75]


def test_the_grid_covers_a_model_that_scores_outside_zero_to_one() -> None:
    logits = [result("q1", True, [7.5, 2.0]), result("q2", False, [-1.5, -1.8])]

    assert score_range(RESULTS, 8) == (0.0, 1.0)
    assert score_range(logits, 8) == (-2, 8)
    thresholds = grid(0.1, *score_range(logits, 8))
    assert thresholds[:3] == [-2.0, -1.0, 0.0] and thresholds[-1] == 7.0
    points = sweep(logits, thresholds, 2, 8)
    assert points[0].declined == 0
    assert candidates(points, 0.0)[0].recall == 1.0


def test_each_threshold_pair_replays_gate_1_over_the_run() -> None:
    points = {(p.top_score_min, p.passage_score_min): p for p in sweep(RESULTS, grid(0.25), 2, 8)}

    off = points[(0.0, 0.0)]
    assert (off.precision, off.recall, off.false_refusal, off.declined) == (1.0, 0.5, 0.0, 1)
    strict = points[(0.5, 0.25)]  # q2 has one score at 0.25 or above: declined
    assert (strict.recall, strict.false_refusal, strict.declined) == (1.0, 0.5, 3)
    assert (0.25, 0.5) not in points  # τ₂ never above τ₁


def test_candidates_keep_false_refusals_within_the_limit() -> None:
    points = sweep(RESULTS, grid(0.25), 2, 8)

    best = candidates(points, max_false_refusal=0.0)

    assert best[0].recall == 1.0 and best[0].false_refusal == 0.0
    report = render_sweep(points, "E8-dev-x", 0.0, "chart.svg")
    assert "| 0.00 (off) | 0.00 | 1.00 | 0.50 | 0.67 | 0.00 | 1 |" in report
    assert "![Abstention precision against recall](chart.svg)" in report


def test_a_retrieval_only_run_is_swept_over_every_question_with_gate_1_alone() -> None:
    retrieval_only = [r.model_copy(update={"generated": False}) for r in RESULTS]
    points = {
        (p.top_score_min, p.passage_score_min): p for p in sweep(retrieval_only, grid(0.25), 2, 8)
    }

    off = points[(0.0, 0.0)]  # q4's stored decline is not counted: no answer was asked for
    assert (off.precision, off.recall, off.false_refusal, off.declined) == (None, 0.0, 0.0, 0)
    strict = points[(0.5, 0.25)]  # q2 (one score at 0.25 or above) and q3 (best 0.3) declined
    assert (strict.precision, strict.recall, strict.false_refusal, strict.declined) == (
        0.5, 0.5, 0.5, 2,
    )  # fmt: skip
    report = render_sweep(list(points.values()), "E8-dev-retrieval-x", 0.1, "c.svg", True)
    assert "gate 1 is replayed alone over every question" in report


def test_a_run_without_rerank_scores_cannot_be_swept() -> None:
    with pytest.raises(ValueError, match="rerank"):
        sweep([result("q1", True, [])], grid(0.5), 2, 8)


def test_the_chart_is_an_svg_with_a_point_each() -> None:
    svg = scatter_svg(
        [(0.5, 0.5), (1.0, 0.0)], title="T", x_label="x", y_label="y", highlight=[(0.5, 0.5)]
    )

    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")
    assert svg.count("<circle") == 3
