"""The ablation table (docs/design.md §12.4), built from the reports' JSON summaries.

`make report` writes `[report].json` next to each Markdown report; `make ablations`
turns the dev-split summaries into `evals/ablations.md`, one row per experiment and
answer mode (all questions, the smoke sample, or retrieval only).
"""

import re
from collections.abc import Sequence
from itertools import groupby
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from verity_rag.config import RunConfig
from verity_rag.evals.charts import scatter_svg
from verity_rag.evals.report import answered, metric_rows, total_tokens
from verity_rag.evals.run import QuestionResult, RunMeta

Answers = Literal["all", "smoke", "none"]

# (column header, report row names that fill it, unit)
COLUMNS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Recall@5", ("Recall@5",), "share"),
    ("Recall@10", ("Recall@10",), "share"),
    ("MRR@10", ("MRR@10",), "share"),
    ("nDCG@10", ("nDCG@10",), "share"),
    ("Correctness", ("Answer correctness", "Answer correctness (uncalibrated judge)"), "share"),
    ("Faithfulness", ("Faithfulness",), "share"),
    ("Citation precision", ("Citation precision",), "share"),
    ("Abstention F1", ("Abstention F1",), "share"),
    ("False refusal", ("False-refusal rate",), "share"),
    ("Tokens/query", ("Tokens per query, mean",), "tokens"),
    ("Latency p95", ("Latency p95",), "seconds"),
    ("Retrieval p95", ("Retrieval latency p95",), "seconds"),
)


class _Summary(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class MetricValue(_Summary):
    value: float | None
    low: float | None
    high: float | None
    n: int


class ReportSummary(_Summary):
    """The numbers of one report, for tables and charts."""

    run_id: str
    experiment: str | None
    description: str | None
    split: str
    started_at: str
    git_sha: str
    git_dirty: bool
    dataset_version: str
    answers: Answers
    questions: int
    answered: int
    report: str  # the Markdown report's file name
    metrics: dict[str, MetricValue]
    generator_tokens: int
    judge_tokens: int


def summarize(
    meta: RunMeta, results: Sequence[QuestionResult], config: RunConfig, report: str
) -> ReportSummary:
    rows = metric_rows(results, config)
    if meta.retrieval_only:
        mode: Answers = "none"
    elif meta.smoke_ids:
        mode = "smoke"
    else:
        mode = "all"
    return ReportSummary(
        run_id=meta.run_id,
        experiment=meta.experiment,
        description=meta.description,
        split="dev" if meta.split == "smoke" else meta.split,
        started_at=meta.started_at,
        git_sha=meta.git_sha,
        git_dirty=meta.git_dirty,
        dataset_version=meta.dataset_version,
        answers=mode,
        questions=len(results),
        answered=len(answered(results)),
        report=report,
        metrics={
            row.name: MetricValue(
                value=row.interval.value,
                low=row.interval.low,
                high=row.interval.high,
                n=row.interval.n,
            )
            for row in rows
        },
        generator_tokens=total_tokens(results, judge=False),
        judge_tokens=total_tokens(results, judge=True),
    )


def load_summaries(reports_dir: Path) -> list[ReportSummary]:
    return [
        ReportSummary.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(reports_dir.glob("*.json"))
    ]


def latest_rows(summaries: Sequence[ReportSummary]) -> list[ReportSummary]:
    """Dev-split runs only; the latest per golden set version, experiment and answer mode.
    Newest golden set first, then in experiment order."""
    latest: dict[tuple[str, str, Answers], ReportSummary] = {}
    for summary in sorted(summaries, key=lambda s: s.started_at):
        if summary.split == "dev":
            key = (summary.dataset_version, summary.experiment or "default", summary.answers)
            latest[key] = summary
    return sorted(latest.values(), key=_order)


def _order(summary: ReportSummary) -> tuple[int, int, str, int]:
    version = re.fullmatch(r"v(\d+)", summary.dataset_version)
    name = summary.experiment or "default"
    number = re.match(r"E(\d+)", name)
    mode = ("all", "smoke", "none").index(summary.answers)
    return (
        -int(version.group(1)) if version else 1,
        int(number.group(1)) if number else 1_000,
        name,
        mode,
    )


CORRECTNESS = ("Answer correctness", "Answer correctness (uncalibrated judge)")
TOKENS = "Tokens per query, mean"


def quality_points(summaries: Sequence[ReportSummary]) -> list[tuple[float, float, str]]:
    """(tokens per query, correctness, experiment) for each latest row with both, on the
    newest golden set version only."""
    rows = latest_rows(summaries)
    points = []
    for summary in (row for row in rows if row.dataset_version == rows[0].dataset_version):
        tokens = summary.metrics.get(TOKENS)
        correct = next((summary.metrics[n] for n in CORRECTNESS if n in summary.metrics), None)
        if tokens and tokens.value is not None and correct and correct.value is not None:
            points.append((tokens.value, correct.value, summary.experiment or "default"))
    return points


def quality_chart(summaries: Sequence[ReportSummary]) -> str | None:
    """The quality-vs-tokens scatter (§12.4), or None with fewer than two points."""
    points = quality_points(summaries)
    if len(points) < 2:
        return None
    most = max(tokens for tokens, _, _ in points)
    return scatter_svg(
        [(tokens, correct) for tokens, correct, _ in points],
        title="Answer correctness against tokens per query (dev)",
        x_label="Tokens per query, mean (generator)",
        y_label="Answer correctness",
        x_range=(0.0, most * 1.15),
        labels=points,
    )


def render_ablations(summaries: Sequence[ReportSummary], chart: str | None = None) -> str:
    lines = [
        "# Ablations",
        "",
        "One change at a time, on the dev split of the golden set (docs/design.md §12.4). "
        "Written by `make ablations` from the reports' JSON summaries in "
        "[reports/](reports/); each report has the run's 95% intervals and metadata.",
        "",
        "Answers: `all` dev questions, the 20-question `smoke` sample, or `none` (retrieval "
        "only, no LLM calls). Retrieval metrics always cover every dev question. Each golden "
        "set version has its own table, newest first: runs on different versions score "
        "different questions, so they can't be compared.",
    ]
    groups = groupby(latest_rows(summaries), key=lambda s: s.dataset_version)
    for index, (version, rows) in enumerate(groups):
        lines += [
            "",
            f"## Golden set {version}",
            "",
            "| Exp | Change | Answers | "
            + " | ".join(header for header, _, _ in COLUMNS)
            + " | Report |",
            "| " + " | ".join(["---"] * (len(COLUMNS) + 4)) + " |",
        ]
        lines += [_row(summary) for summary in rows]
        if chart and index == 0:
            lines += [
                "",
                f"Quality against cost on golden set {version}, for rows with answers:",
                "",
                f"![Correctness against tokens]({chart})",
            ]
    return "\n".join(lines) + "\n"


def _row(summary: ReportSummary) -> str:
    values = [_cell(summary, names, unit) for _, names, unit in COLUMNS]
    return (
        f"| {summary.experiment or 'default'} | {summary.description or ''} | "
        f"{summary.answers} | " + " | ".join(values) + f" | [report](reports/{summary.report}) |"
    )


def _cell(summary: ReportSummary, names: Sequence[str], unit: str) -> str:
    metric = next((summary.metrics[name] for name in names if name in summary.metrics), None)
    if metric is None or metric.value is None:
        return "n/a"
    if unit == "tokens":
        return f"{metric.value:,.0f}"
    if unit == "seconds":
        return f"{metric.value:.1f} s"
    return f"{metric.value:.3f}"
