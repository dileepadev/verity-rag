"""The CI eval gate (docs/design.md §12.5): smoke-set metrics checked against
`evals/thresholds.yaml` and the baseline committed on the base branch.

Retrieval metrics cover every dev question (no LLM calls); answer metrics cover
the smoke set, a stratified sample of dev questions that get an answer and a
verdict. A metric fails a check when it is past an absolute limit, or when it
is worse than the baseline by more than `max_drop`.
"""

import json
import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from verity_rag.config import RunConfig
from verity_rag.evals.golden import GoldenRecord
from verity_rag.evals.metrics import (
    abstention_precision,
    abstention_recall,
    false_refusal_rate,
    ndcg_at,
    percentile,
    reciprocal_rank,
)
from verity_rag.evals.report import (
    abstention_f1,
    correctness_statistic,
    generator_tokens,
    hits,
    latencies,
    recall_score,
    retrieval_statistic,
)
from verity_rag.evals.run import QuestionResult, RunMeta

# Metrics where a higher value is worse; every other metric is better when higher.
LOWER_IS_BETTER = frozenset({"false_refusal", "p95_latency_s", "tokens_per_query"})
EPSILON = 1e-9  # float noise: a value exactly at the limit passes

Metrics = dict[str, float | None]


class _Thresholds(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SmokeConfig(_Thresholds):
    """Which dev questions get an answer in the smoke run."""

    size: int = Field(gt=0)
    stratify_by: Literal["category"] = "category"
    seed: int


class RegressionConfig(_Thresholds):
    """The largest drop allowed against the baseline, for the metrics listed."""

    baseline: Path
    max_drop: float | None = Field(default=None, ge=0)
    metrics: list[str] = Field(default_factory=list)


class Thresholds(_Thresholds):
    """`evals/thresholds.yaml` (Appendix C). A human chooses the values (AGENTS.md)."""

    absolute: dict[str, float] = Field(default_factory=dict)
    regression: RegressionConfig
    smoke: SmokeConfig

    @model_validator(mode="after")
    def _limit_names(self) -> Self:
        for name in self.absolute:
            if not name.endswith(("_min", "_max")):
                raise ValueError(f"absolute limit {name!r} must end in _min or _max")
        if self.regression.metrics and self.regression.max_drop is None:
            raise ValueError("regression.metrics needs regression.max_drop")
        return self


def load_thresholds(path: Path) -> Thresholds:
    with path.open(encoding="utf-8") as thresholds_file:
        return Thresholds.model_validate(yaml.safe_load(thresholds_file))


def smoke_sample(records: Sequence[GoldenRecord], config: SmokeConfig) -> list[GoldenRecord]:
    """A stratified sample: each category gets its share of `size` (largest remainder),
    and the questions within a category are drawn with a fixed seed."""
    if config.size >= len(records):
        return sorted(records, key=lambda record: record.id)
    groups: dict[str, list[GoldenRecord]] = defaultdict(list)
    for record in sorted(records, key=lambda record: record.id):
        groups[str(getattr(record, config.stratify_by))].append(record)
    quotas = {key: config.size * len(group) / len(records) for key, group in groups.items()}
    counts = {key: math.floor(quota) for key, quota in quotas.items()}
    by_remainder = sorted(groups, key=lambda key: (counts[key] - quotas[key], key))
    for key in by_remainder[: config.size - sum(counts.values())]:
        counts[key] += 1
    rng = random.Random(config.seed)
    chosen = [record for key in sorted(groups) for record in rng.sample(groups[key], counts[key])]
    return sorted(chosen, key=lambda record: record.id)


def gate_metrics(results: Sequence[QuestionResult], config: RunConfig) -> Metrics:
    """Point estimates: retrieval over every result, the rest over generated answers."""
    cutoff = config.rank_cutoff
    answered = [result for result in results if result.generated]
    answerable = [result.answerable for result in answered]
    abstained = [result.abstained for result in answered]
    seconds = latencies(answered)
    tokens = generator_tokens(answered)
    metrics: Metrics = {
        f"recall_at_{k}": retrieval_statistic(recall_score(k))(results) for k in config.recall_at
    }
    metrics |= {
        f"mrr_at_{cutoff}": retrieval_statistic(lambda r: reciprocal_rank(hits(r), cutoff))(
            results
        ),
        f"ndcg_at_{cutoff}": retrieval_statistic(
            lambda r: ndcg_at(hits(r), r.evidence_count, cutoff)
        )(results),
        "correctness": correctness_statistic(config.partial_credit)(answered),
        "abstention_precision": abstention_precision(answerable, abstained),
        "abstention_recall": abstention_recall(answerable, abstained),
        "abstention_f1": abstention_f1(answered),
        "false_refusal": false_refusal_rate(answerable, abstained),
        "p95_latency_s": percentile(seconds, 95),
        "tokens_per_query": max(tokens, default=None),
    }
    return metrics


@dataclass(frozen=True, slots=True)
class Check:
    """One limit on one metric. `passed` is None when the metric has no value."""

    metric: str
    kind: Literal["absolute", "regression"]
    bound: Literal["min", "max"]  # the value must be at least (min) or at most (max) `limit`
    limit: float | None
    value: float | None
    passed: bool | None
    reason: str = ""


def check_absolute(
    metrics: Mapping[str, float | None], limits: Mapping[str, float]
) -> list[Check]:
    """`recall_at_10_min: 0.88` checks `recall_at_10 >= 0.88`; `_max` checks `<=`."""
    checks = []
    for name, limit in limits.items():
        metric, suffix = name.rsplit("_", 1)
        bound: Literal["min", "max"] = "min" if suffix == "min" else "max"
        if metric not in metrics:
            checks.append(Check(metric, "absolute", bound, limit, None, False, "not measured"))
            continue
        value = metrics[metric]
        if value is None:
            checks.append(Check(metric, "absolute", bound, limit, None, None, "no value"))
            continue
        checks.append(Check(metric, "absolute", bound, limit, value, _within(value, bound, limit)))
    return checks


def check_regression(
    metrics: Mapping[str, float | None],
    baseline: Mapping[str, float | None],
    names: Sequence[str],
    max_drop: float,
) -> list[Check]:
    """A metric fails when it is worse than the baseline by more than `max_drop`."""
    checks = []
    for metric in names:
        bound: Literal["min", "max"] = "max" if metric in LOWER_IS_BETTER else "min"
        if metric not in metrics:
            checks.append(Check(metric, "regression", bound, None, None, False, "not measured"))
            continue
        value, base = metrics[metric], baseline.get(metric)
        if value is None or base is None:
            checks.append(Check(metric, "regression", bound, None, value, None, "no value"))
            continue
        limit = base + max_drop if bound == "max" else base - max_drop
        checks.append(
            Check(metric, "regression", bound, limit, value, _within(value, bound, limit))
        )
    return checks


def _within(value: float, bound: Literal["min", "max"], limit: float) -> bool:
    return value >= limit - EPSILON if bound == "min" else value <= limit + EPSILON


class GateResult(BaseModel):
    """`smoke.json`, and the shape of `evals/baseline.json` once committed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    git_sha: str
    dataset_sha256: str
    smoke_ids: list[str]
    retrieval_questions: int
    answered_questions: int
    metrics: Metrics


def gate_result(meta: RunMeta, results: Sequence[QuestionResult], config: RunConfig) -> GateResult:
    return GateResult(
        run_id=meta.run_id,
        git_sha=meta.git_sha,
        dataset_sha256=meta.dataset_sha256,
        smoke_ids=sorted(result.id for result in results if result.generated),
        retrieval_questions=len(results),
        answered_questions=sum(result.generated for result in results),
        metrics=gate_metrics(results, config),
    )


def load_baseline(path: Path) -> GateResult | None:
    """The baseline, or None when the base branch has none yet."""
    if not path.is_file():
        return None
    return GateResult.model_validate(json.loads(path.read_text(encoding="utf-8")))


def comparable(current: GateResult, baseline: GateResult) -> bool:
    """Deltas mean something only on the same questions."""
    return (
        current.dataset_sha256 == baseline.dataset_sha256
        and current.smoke_ids == baseline.smoke_ids
    )


def run_checks(
    current: GateResult, baseline: GateResult | None, thresholds: Thresholds
) -> list[Check]:
    checks = check_absolute(current.metrics, thresholds.absolute)
    regression = thresholds.regression
    if baseline is not None and comparable(current, baseline) and regression.max_drop is not None:
        checks += check_regression(
            current.metrics, baseline.metrics, regression.metrics, regression.max_drop
        )
    return checks


def failed(checks: Sequence[Check]) -> bool:
    return any(check.passed is False for check in checks)


def render_comment(
    current: GateResult, baseline: GateResult | None, checks: Sequence[Check]
) -> str:
    """The sticky PR comment: verdict, metrics with deltas, and the limits that apply."""
    verdict = "❌ Eval gate failed" if failed(checks) else "✅ Eval gate passed"
    lines = [
        f"## {verdict}",
        "",
        f"Run `{current.run_id}`: retrieval on {current.retrieval_questions} dev questions, "
        f"answers on {current.answered_questions} smoke questions.",
        "",
        _baseline_line(current, baseline),
        "",
        "| Metric | Baseline | This PR | Δ | Limits | Check |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    shown = baseline if baseline is not None and comparable(current, baseline) else None
    for metric, value in current.metrics.items():
        base = shown.metrics.get(metric) if shown is not None else None
        mine = [check for check in checks if check.metric == metric]
        lines.append(
            f"| {metric} | {_value(metric, base)} | {_value(metric, value)} | "
            f"{_delta(metric, value, base)} | {_limits(mine)} | {_status(mine)} |"
        )
    unknown = [check for check in checks if check.metric not in current.metrics]
    lines += [f"| {check.metric} | | | | | ❌ {check.reason} |" for check in unknown]
    lines += [
        "",
        "Limits come from `evals/thresholds.yaml`. A PR that changes these numbers "
        "updates `evals/baseline.json` (`make smoke baseline`).",
    ]
    return "\n".join(lines) + "\n"


def _baseline_line(current: GateResult, baseline: GateResult | None) -> str:
    if baseline is None:
        return "No baseline on the base branch yet: only the absolute limits apply."
    if not comparable(current, baseline):
        return (
            f"The baseline (`{baseline.run_id}`) was measured on other questions, so there "
            "are no deltas and only the absolute limits apply."
        )
    return f"Baseline: `{baseline.run_id}` from the base branch."


def _value(metric: str, value: float | None) -> str:
    if value is None:
        return "n/a"
    if metric == "p95_latency_s":
        return f"{value:.2f} s"
    if metric == "tokens_per_query":
        return f"{value:,.0f}"
    return f"{value:.3f}"


def _delta(metric: str, value: float | None, base: float | None) -> str:
    if value is None or base is None:
        return ""
    change = value - base
    if abs(change) < EPSILON:
        return "0"
    better = change < 0 if metric in LOWER_IS_BETTER else change > 0
    sign = "+" if change > 0 else "-"
    return f"{sign}{_value(metric, abs(change))} {'▲' if better else '▼'}"


def _limits(checks: Sequence[Check]) -> str:
    parts = []
    for check in checks:
        if check.limit is None:
            continue
        sign = "≥" if check.bound == "min" else "≤"
        note = " (vs baseline)" if check.kind == "regression" else ""
        parts.append(f"{sign} {_value(check.metric, check.limit)}{note}")
    return "; ".join(parts)


def _status(checks: Sequence[Check]) -> str:
    if not checks:
        return ""
    if any(check.passed is False for check in checks):
        return "❌ " + "; ".join(check.reason or check.kind for check in checks if not check.passed)
    if all(check.passed is None for check in checks):
        return "n/a"
    return "✅"
