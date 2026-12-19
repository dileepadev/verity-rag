from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from verity_rag.config import DEFAULT_CONFIG_PATH, RunConfig, load_settings
from verity_rag.evals.gate import (
    GateResult,
    SmokeConfig,
    Thresholds,
    check_absolute,
    check_regression,
    failed,
    gate_metrics,
    load_thresholds,
    render_comment,
    run_checks,
    smoke_sample,
)
from verity_rag.evals.golden import GoldenRecord
from verity_rag.evals.run import CallRecord, QuestionResult, RetrievedRecord

REPO_ROOT = Path(__file__).resolve().parents[3]

# golden_v0's dev split: 35 questions.
DEV_CATEGORIES = {
    "factoid": 7,
    "false_premise": 3,
    "multi_hop": 3,
    "numeric_conditional": 8,
    "paraphrase": 5,
    "table_lookup": 2,
    "unanswerable": 7,
}


@pytest.fixture
def config() -> RunConfig:
    return load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH).evals.run


def dev_records() -> list[GoldenRecord]:
    records: list[GoldenRecord] = []
    for category, count in DEV_CATEGORIES.items():
        for _ in range(count):
            records.append(
                GoldenRecord(
                    id=f"q{len(records) + 1:03d}",
                    category=category,  # type: ignore[arg-type]
                    split="dev",
                    dataset_version="v0",
                )
            )
    return records


def result(item_id: str, hits_at: int | None = 1, **fields: Any) -> QuestionResult:
    """A result with its one gold evidence item at rank `hits_at` (None: not retrieved)."""
    retrieved = [
        RetrievedRecord(
            chunk_id=f"c{rank}",
            source_id="act",
            page_start=rank,
            page_end=rank,
            distance=0.1,
            hits=[0] if rank == hits_at else [],
        )
        for rank in range(1, 21)
    ]
    values: dict[str, Any] = {
        "id": item_id,
        "category": "factoid",
        "answerable": True,
        "evidence_count": 1,
        "retrieved": retrieved,
        "retrieval_seconds": 0.5,
        "answer": "Ten days [S1].",
        "abstained": False,
        "generation_error": None,
        "generator": CallRecord(
            model="gen",
            cached=False,
            input_tokens=4000,
            output_tokens=500,
            reasoning_tokens=200,
            seconds=2.0,
        ),
        "verdict": "yes",
        "judge_notes": "",
        "judge_error": None,
        "judge": None,
    }
    return QuestionResult.model_validate(values | fields)


def retrieval_only(item_id: str, hits_at: int | None = 1) -> QuestionResult:
    return result(item_id, hits_at, generated=False, answer="", generator=None, verdict=None)


def gate(metrics: dict[str, float | None], smoke_ids: list[str] | None = None) -> GateResult:
    return GateResult(
        run_id="default-smoke-a1b2c3d-12345678",
        git_sha="a1b2c3d",
        dataset_sha256="d" * 64,
        smoke_ids=smoke_ids or ["q001", "q002"],
        retrieval_questions=35,
        answered_questions=20,
        metrics=metrics,
    )


def test_the_smoke_sample_gives_each_category_its_share() -> None:
    records = dev_records()

    sample = smoke_sample(records, SmokeConfig(size=20, seed=16))

    counts = Counter(record.category for record in sample)
    # 20 of 35 by largest remainder: paraphrase, false_premise and multi_hop round up.
    assert counts == {
        "factoid": 4,
        "false_premise": 2,
        "multi_hop": 2,
        "numeric_conditional": 4,
        "paraphrase": 3,
        "table_lookup": 1,
        "unanswerable": 4,
    }
    assert sample == sorted(sample, key=lambda record: record.id)


def test_the_smoke_sample_is_fixed_by_its_seed() -> None:
    records = dev_records()

    first = smoke_sample(records, SmokeConfig(size=20, seed=16))
    again = smoke_sample(list(reversed(records)), SmokeConfig(size=20, seed=16))
    other = smoke_sample(records, SmokeConfig(size=20, seed=17))

    assert first == again
    assert first != other


def test_a_smoke_sample_larger_than_the_split_takes_every_question() -> None:
    records = dev_records()[:5]

    assert smoke_sample(records, SmokeConfig(size=20, seed=16)) == records


def test_the_repo_thresholds_file_is_valid() -> None:
    thresholds = load_thresholds(REPO_ROOT / "evals/thresholds.yaml")

    assert thresholds.smoke.size == 20
    assert thresholds.absolute["tokens_per_query_max"] == 6000


def test_a_limit_must_say_whether_it_is_a_floor_or_a_ceiling() -> None:
    with pytest.raises(ValidationError, match="_min or _max"):
        Thresholds.model_validate(
            {
                "absolute": {"recall_at_10": 0.8},
                "regression": {"baseline": "evals/baseline.json"},
                "smoke": {"size": 20, "seed": 1},
            }
        )


def test_regression_metrics_need_a_max_drop() -> None:
    with pytest.raises(ValidationError, match="max_drop"):
        Thresholds.model_validate(
            {
                "regression": {"baseline": "evals/baseline.json", "metrics": ["recall_at_10"]},
                "smoke": {"size": 20, "seed": 1},
            }
        )


def test_floors_and_ceilings_pass_at_the_limit_and_fail_past_it() -> None:
    metrics = {"recall_at_10": 0.8, "false_refusal": 0.1, "tokens_per_query": 6001.0}

    checks = check_absolute(
        metrics,
        {"recall_at_10_min": 0.8, "false_refusal_max": 0.1, "tokens_per_query_max": 6000},
    )

    assert [(check.metric, check.passed) for check in checks] == [
        ("recall_at_10", True),
        ("false_refusal", True),
        ("tokens_per_query", False),
    ]
    assert failed(checks)


def test_an_unknown_metric_fails_and_a_missing_value_is_skipped() -> None:
    checks = check_absolute(
        {"p95_latency_s": None}, {"faithfulness_min": 0.9, "p95_latency_s_max": 10}
    )

    assert [(check.metric, check.passed, check.reason) for check in checks] == [
        ("faithfulness", False, "not measured"),
        ("p95_latency_s", None, "no value"),
    ]


def test_a_drop_past_max_drop_fails_in_either_direction() -> None:
    baseline = {"recall_at_10": 0.70, "false_refusal": 0.10}

    within = check_regression(
        {"recall_at_10": 0.67, "false_refusal": 0.13}, baseline, list(baseline), 0.03
    )
    past = check_regression(
        {"recall_at_10": 0.66, "false_refusal": 0.14}, baseline, list(baseline), 0.03
    )

    assert [check.passed for check in within] == [True, True]
    assert [check.passed for check in past] == [False, False]
    assert [check.bound for check in past] == ["min", "max"]


def test_a_better_metric_never_fails_the_regression_check() -> None:
    checks = check_regression(
        {"recall_at_10": 0.95, "false_refusal": 0.0},
        {"recall_at_10": 0.70, "false_refusal": 0.10},
        ["recall_at_10", "false_refusal"],
        0.0,
    )

    assert not failed(checks)


def test_regression_is_skipped_against_a_baseline_on_other_questions() -> None:
    thresholds = Thresholds.model_validate(
        {
            "regression": {
                "baseline": "evals/baseline.json",
                "max_drop": 0.03,
                "metrics": ["recall_at_10"],
            },
            "smoke": {"size": 20, "seed": 1},
        }
    )
    current = gate({"recall_at_10": 0.5})

    same = run_checks(current, gate({"recall_at_10": 0.9}), thresholds)
    other = run_checks(current, gate({"recall_at_10": 0.9}, ["q003"]), thresholds)

    assert failed(same)
    assert other == []


def test_retrieval_counts_every_question_and_answers_only_the_smoke_ones(
    config: RunConfig,
) -> None:
    results = [
        result("q001", hits_at=1),
        retrieval_only("q002", hits_at=None),
        result("q003", answerable=False, abstained=True, evidence_count=0, verdict="yes"),
    ]

    metrics = gate_metrics(results, config)

    assert metrics["recall_at_10"] == 0.5  # q001 and q002
    assert metrics["mrr_at_10"] == 0.5
    assert metrics["correctness"] == 1.0  # q001 and q003; q002 has no verdict
    assert metrics["abstention_recall"] == 1.0
    assert metrics["false_refusal"] == 0.0  # q002 is not an answered question
    assert metrics["tokens_per_query"] == 4500
    assert metrics["p95_latency_s"] == 2.5


def test_the_comment_shows_the_verdict_deltas_and_limits() -> None:
    baseline = gate({"recall_at_10": 0.70, "false_refusal": 0.10, "tokens_per_query": 4500.0})
    current = gate({"recall_at_10": 0.60, "false_refusal": 0.05, "tokens_per_query": 4600.0})
    checks = check_absolute(current.metrics, {"tokens_per_query_max": 6000}) + check_regression(
        current.metrics, baseline.metrics, ["recall_at_10"], 0.03
    )

    comment = render_comment(current, baseline, checks)

    assert comment.startswith("## ❌ Eval gate failed")
    assert (
        "| recall_at_10 | 0.700 | 0.600 | -0.100 ▼ | ≥ 0.670 (vs baseline) | ❌ regression |"
        in (comment)
    )
    assert "| false_refusal | 0.100 | 0.050 | -0.050 ▲ |  |  |" in comment
    assert "| tokens_per_query | 4,500 | 4,600 | +100 ▼ | ≤ 6,000 | ✅ |" in comment


def test_the_comment_without_a_baseline_says_so() -> None:
    current = gate({"recall_at_10": 0.6})

    comment = render_comment(current, None, [])

    assert comment.startswith("## ✅ Eval gate passed")
    assert "No baseline on the base branch yet" in comment
    assert "| recall_at_10 | n/a | 0.600 |  |  |  |" in comment
