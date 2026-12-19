from pathlib import Path
from typing import Any

import pytest

from verity_rag.config import DEFAULT_CONFIG_PATH, RunConfig, load_settings
from verity_rag.evals.ablations import (
    MetricValue,
    ReportSummary,
    latest_rows,
    quality_chart,
    quality_points,
    render_ablations,
    summarize,
)
from verity_rag.evals.run import QuestionResult, RetrievedRecord, RunMeta

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def config() -> RunConfig:
    return load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH).evals.run


def meta(**fields: Any) -> RunMeta:
    values: dict[str, Any] = {
        "run_id": "E1-dev-a1b2c3d-12345678",
        "experiment": "E1",
        "split": "dev",
        "started_at": "2026-12-20T10:00:00+00:00",
        "git_sha": "a1b2c3d4e5f6",
        "git_dirty": False,
        "inputs_hash": "1" * 64,
        "config_hash": "2" * 64,
        "prompt_hashes": {},
        "dataset_path": "golden.jsonl",
        "dataset_version": "v0",
        "dataset_sha256": "3" * 64,
        "models": {},
        "embedding_model": "embed",
        "chunker_version": "structure-v1",
        "retrieval_depth": 50,
        "generator_top_k": 8,
        "question_count": 1,
        "description": "Structure-aware chunking",
    }
    return RunMeta.model_validate(values | fields)


def retrieval_only_result() -> QuestionResult:
    return QuestionResult(
        id="q001",
        generated=False,
        category="factoid",
        answerable=True,
        evidence_count=1,
        retrieved=[
            RetrievedRecord(
                chunk_id="c1", source_id="act", page_start=1, page_end=1, distance=0.1, hits=[]
            ),
            RetrievedRecord(
                chunk_id="c2", source_id="act", page_start=2, page_end=2, distance=0.2, hits=[0]
            ),
        ],
        retrieval_seconds=0.1,
        answer="",
        abstained=False,
        generation_error=None,
        generator=None,
        verdict=None,
        judge_notes="",
        judge_error=None,
        judge=None,
    )


def summary(
    experiment: str, answers: str, started: str, recall: float, version: str = "v0"
) -> ReportSummary:
    return ReportSummary(
        run_id=f"{experiment}-{answers}-{started}",
        experiment=experiment,
        description=f"{experiment} change",
        split="dev",
        started_at=started,
        git_sha="a1b2c3d",
        git_dirty=False,
        dataset_version=version,
        answers=answers,  # type: ignore[arg-type]
        questions=35,
        answered=0 if answers == "none" else 35,
        report=f"{experiment}.md",
        metrics={"Recall@10": MetricValue(value=recall, low=None, high=None, n=28)},
        generator_tokens=0,
        judge_tokens=0,
    )


def test_a_retrieval_only_summary_has_no_answer_metrics(config: RunConfig) -> None:
    found = summarize(meta(retrieval_only=True), [retrieval_only_result()], config, "r.md")

    assert found.answers == "none"
    assert found.answered == 0
    assert found.metrics["Recall@10"].value == 1.0
    assert found.metrics["MRR@10"].value == 0.5
    assert found.metrics["Abstention F1"].value is None


def test_a_smoke_run_counts_as_dev(config: RunConfig) -> None:
    found = summarize(
        meta(split="smoke", smoke_ids=["q002"]), [retrieval_only_result()], config, "s.md"
    )

    assert (found.split, found.answers) == ("dev", "smoke")


def test_the_table_keeps_the_latest_run_per_experiment_and_mode() -> None:
    summaries = [
        summary("E10", "none", "2026-12-20T09:00:00", 0.9),
        summary("E2", "none", "2026-12-20T09:00:00", 0.7),
        summary("E2", "none", "2026-12-21T09:00:00", 0.8),
        summary("E2", "all", "2026-12-20T09:00:00", 0.7),
        summary("E0", "all", "2026-12-16T09:00:00", 0.6),
        summary("E0", "all", "2026-12-16T09:00:00", 0.6).model_copy(update={"split": "test"}),
    ]

    rows = latest_rows(summaries)

    assert [(row.experiment, row.answers, row.started_at[:10]) for row in rows] == [
        ("E0", "all", "2026-12-16"),
        ("E2", "all", "2026-12-20"),
        ("E2", "none", "2026-12-21"),
        ("E10", "none", "2026-12-20"),
    ]


def test_the_table_shows_missing_metrics_as_n_a() -> None:
    table = render_ablations([summary("E1", "none", "2026-12-20T09:00:00", 0.75)])

    assert "| E1 | E1 change | none | n/a | 0.750 | n/a |" in table
    assert "[report](reports/E1.md)" in table


def test_each_golden_set_version_has_its_own_table_newest_first() -> None:
    summaries = [
        summary("E1", "none", "2026-12-19T09:00:00", 0.7),
        summary("E0", "all", "2026-12-16T09:00:00", 0.6),
        summary("E1", "none", "2026-12-20T09:00:00", 0.8, version="v1"),
    ]

    rows = latest_rows(summaries)
    table = render_ablations(summaries)

    assert [(row.dataset_version, row.experiment) for row in rows] == [
        ("v1", "E1"),
        ("v0", "E0"),
        ("v0", "E1"),
    ]
    assert table.index("## Golden set v1") < table.index("## Golden set v0")
    assert table.count("| Exp | Change | Answers |") == 2
    v1_table = table[table.index("## Golden set v1") : table.index("## Golden set v0")]
    assert "| 0.800 |" in v1_table
    assert "| 0.700 |" not in v1_table


def test_the_quality_chart_plots_rows_with_answers_on_the_newest_golden_set() -> None:
    def with_answers(
        experiment: str, tokens: float, correct: float, version: str = "v1"
    ) -> ReportSummary:
        base = summary(experiment, "all", "2026-12-20T10:00:00+00:00", 0.6, version=version)
        metrics = dict(base.metrics)
        metrics["Tokens per query, mean"] = MetricValue(value=tokens, low=None, high=None, n=5)
        metrics["Answer correctness"] = MetricValue(value=correct, low=0.5, high=0.9, n=5)
        return base.model_copy(update={"metrics": metrics})

    summaries = [
        with_answers("E0", 4000.0, 0.7),
        with_answers("E4", 3000.0, 0.8),
        with_answers("E4", 2000.0, 0.5, version="v0"),
    ]

    assert quality_points(summaries) == [(4000.0, 0.7, "E0"), (3000.0, 0.8, "E4")]
    chart = quality_chart(summaries)
    assert chart is not None and chart.count("<circle") == 2 and ">E4</text>" in chart
    assert quality_chart(summaries[:1]) is None
