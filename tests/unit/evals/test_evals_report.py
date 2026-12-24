from pathlib import Path
from typing import Any

import pytest

from verity_rag.config import DEFAULT_CONFIG_PATH, RunConfig, load_settings
from verity_rag.evals.report import failure_tag, failures, metric_rows, render, report_name
from verity_rag.evals.run import CallRecord, QuestionResult, RetrievedRecord, RunMeta

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def config() -> RunConfig:
    return load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH).evals.run


def result(item_id: str, hits_at: int | None = 1, **fields: Any) -> QuestionResult:
    """A result whose gold evidence is at rank `hits_at` (None: not retrieved)."""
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
            input_tokens=1000,
            output_tokens=100,
            reasoning_tokens=60,
            seconds=1.5,
        ),
        "verdict": "yes",
        "judge_notes": "",
        "judge_error": None,
        "judge": None,
    }
    return QuestionResult.model_validate(values | fields)


META = RunMeta(
    run_id="E0-dev-a1b2c3d-12345678",
    experiment="E0",
    split="dev",
    started_at="2026-12-20T10:00:00+00:00",
    git_sha="a1b2c3d4e5f6",
    git_dirty=False,
    inputs_hash="1" * 64,
    config_hash="2" * 64,
    prompt_hashes={"prompts/answer_v2.md": "3" * 64},
    dataset_path="evals/datasets/golden_v0.jsonl",
    dataset_version="v0",
    dataset_sha256="4" * 64,
    models={"generator": "gen", "judge": "judge"},
    embedding_model="embed",
    chunker_version="fixed-512-v1",
    retrieval_depth=50,
    generator_top_k=8,
    question_count=4,
)


def rows(results: list[QuestionResult], config: RunConfig) -> dict[str, Any]:
    return {row.name: row.interval for row in metric_rows(results, config)}


def test_retrieval_metrics_over_answerable_questions(config: RunConfig) -> None:
    results = [
        result("q1", hits_at=1),
        result("q2", hits_at=7),
        result("q3", hits_at=None),
        result("q4", answerable=False, evidence_count=0, abstained=True),
    ]

    found = rows(results, config)

    assert found["Recall@5"].value == pytest.approx(1 / 3)
    assert found["Recall@10"].value == pytest.approx(2 / 3)
    assert found["MRR@10"].value == pytest.approx((1 + 1 / 7) / 3)
    assert found["Recall@10"].n == 3
    assert found["Recall@10"].low is not None


def test_correctness_and_abstention(config: RunConfig) -> None:
    results = [
        result("q1", verdict="yes"),
        result("q2", verdict="partial"),
        result("q3", verdict=None, judge_error="unreadable"),
        result("q4", answerable=False, evidence_count=0, abstained=True, verdict="yes"),
        result("q5", abstained=True, verdict="no"),
    ]

    found = rows(results, config)

    assert found["Answer correctness (uncalibrated judge)"].value == pytest.approx(2.5 / 4)
    assert found["Answer correctness (uncalibrated judge)"].n == 4
    assert found["Abstention recall"].value == 1.0
    assert found["Abstention precision"].value == 0.5
    assert found["False-refusal rate"].value == 0.25


def test_latency_leaves_out_cached_answers(config: RunConfig) -> None:
    cached = CallRecord(
        model="gen",
        cached=True,
        input_tokens=1000,
        output_tokens=100,
        reasoning_tokens=None,
        seconds=0.0,
    )
    results = [result("q1"), result("q2", generator=cached)]

    found = rows(results, config)

    assert found["Latency p50"].value == 2.0
    assert found["Latency p50"].n == 1
    assert found["Tokens per query, mean"].value == 1100


def test_failure_tags(config: RunConfig) -> None:
    cutoff = config.rank_cutoff

    assert failure_tag(result("q", hits_at=None), cutoff) == "R1"
    assert failure_tag(result("q", hits_at=15), cutoff) == "R2"
    assert failure_tag(result("q", abstained=True), cutoff) == "A1"
    assert failure_tag(result("q", answerable=False, evidence_count=0), cutoff) == "A2"
    assert failure_tag(result("q", hits_at=2), cutoff) == "?"
    cut = result("q", hits_at=2).model_copy(update={"generation_error": "cut off"})
    assert failure_tag(cut, cutoff) == "cut-off"


def test_failures_are_questions_not_fully_right() -> None:
    results = [result("q1"), result("q2", verdict="partial"), result("q3", verdict=None)]

    assert [r.id for r in failures(results)] == ["q2", "q3"]


def test_the_report_has_the_table_failures_and_metadata(config: RunConfig) -> None:
    results = [result("q1"), result("q2", hits_at=None, verdict="no", judge_notes="a | b")]

    report = render(META, results, config)

    assert report.startswith("# Eval report: E0, dev split\n")
    assert "| Recall@10 | 0.500 |" in report
    assert "| q2 | factoid | no | R1 | a / b |" in report
    assert "- Commit: `a1b2c3d4e5f6`" in report
    assert "fixed-512-v1" in report


def test_report_name() -> None:
    assert report_name(META) == "2026-12-20-a1b2c3d-E0-dev.md"


def test_faithfulness_and_citation_metrics(config: RunConfig) -> None:
    cited = [
        {"sentence": "Ten days", "label": "S1", "supported": "yes"},
        {"sentence": "Paid", "label": "S2", "supported": "no"},
    ]
    results = [
        result("q1", faithful="yes", citations=cited, answer="Ten days [S1]. Paid [S2]."),
        result("q2", hits_at=3, faithful="no", answer="Leave [S2]."),  # evidence is S3
        result("q3", answer="Nothing cited."),
    ]

    rows = {row.name: row.interval.value for row in metric_rows(results, config)}

    assert rows["Faithfulness"] == 0.5
    assert rows["Citation precision"] == 0.5  # q1 only has decided pairs
    assert rows["Citation recall"] == pytest.approx(1 / 3)  # q1 cites its evidence (S1)
