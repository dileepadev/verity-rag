"""The eval report (`make report`): a Markdown table of a run's metrics.

Retrieval metrics cover every question in the run; answer metrics cover the
questions that got an answer (all of them, except in a smoke run).

Headline metrics carry 95% bootstrap intervals over questions (§12.2). The
failure list feeds error analysis (§12.6); only R1, R2, A1 and A2 can be told
from the numbers, so other failures are left for the maintainer to tag.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from verity_rag.config import RunConfig
from verity_rag.evals.metrics import (
    Interval,
    abstention_precision,
    abstention_recall,
    bootstrap,
    f1,
    false_refusal_rate,
    first_evidence_rank,
    mean,
    ndcg_at,
    percentile,
    recall_at,
    reciprocal_rank,
    verdict_score,
)
from verity_rag.evals.run import QuestionResult, RunMeta
from verity_rag.generation.citations import citation_pairs

Statistic = Callable[[Sequence[QuestionResult]], float | None]


@dataclass(frozen=True, slots=True)
class Row:
    """One line of the metrics table."""

    name: str
    interval: Interval
    unit: str = "share"  # "share", "seconds" or "tokens"


def hits(result: QuestionResult) -> list[list[int]]:
    return [chunk.hits for chunk in result.retrieved]


def with_evidence(results: Sequence[QuestionResult]) -> list[QuestionResult]:
    """Answerable questions with gold evidence: the ones retrieval is scored on."""
    return [result for result in results if result.answerable and result.evidence_count]


def recall_score(k: int) -> Callable[[QuestionResult], float]:
    def score(result: QuestionResult) -> float:
        return recall_at(hits(result), result.evidence_count, k)

    return score


def retrieval_statistic(score: Callable[[QuestionResult], float]) -> Statistic:
    def statistic(results: Sequence[QuestionResult]) -> float | None:
        return mean([score(result) for result in with_evidence(results)])

    return statistic


def abstention_statistic(
    rate: Callable[[Sequence[bool], Sequence[bool]], float | None],
) -> Statistic:
    def statistic(results: Sequence[QuestionResult]) -> float | None:
        return rate([r.answerable for r in results], [r.abstained for r in results])

    return statistic


def abstention_f1(results: Sequence[QuestionResult]) -> float | None:
    answerable = [r.answerable for r in results]
    abstained = [r.abstained for r in results]
    return f1(abstention_precision(answerable, abstained), abstention_recall(answerable, abstained))


def faithfulness(results: Sequence[QuestionResult]) -> float | None:
    """Share of judged answers whose every claim the cited sources support (judge v2)."""
    return mean([float(r.faithful == "yes") for r in results if r.faithful is not None])


def citation_precision(results: Sequence[QuestionResult]) -> float | None:
    """Per answer, the share of its (sentence, source) pairs the judge found supported;
    the mean over answers with at least one decided pair (judge v2)."""
    shares = []
    for result in results:
        decided = [c.supported for c in result.citations if c.supported is not None]
        if decided:
            shares.append(sum(s == "yes" for s in decided) / len(decided))
    return mean(shares)


def citation_recall(results: Sequence[QuestionResult]) -> float | None:
    """Per answered question with gold evidence, the share of its evidence items found in
    the sources the answer cites (no judge: the retrieved chunks' evidence hits)."""
    shares = []
    for result in results:
        if not result.answerable or not result.evidence_count or result.abstained:
            continue
        cited = {pair.label for pair in citation_pairs(result.answer)}
        found: set[int] = set()
        for label in cited:
            found.update(_source_hits(result, int(label[1:]) - 1))
        shares.append(len(found) / result.evidence_count)
    return mean(shares)


def _source_hits(result: QuestionResult, position: int) -> set[int]:
    """The evidence items in the source at `position`: its chunks by id when the run
    stored its sources (merged sources list several), else the retrieved chunk there."""
    if not result.sources:
        if 0 <= position < len(result.retrieved):
            return set(result.retrieved[position].hits)
        return set()
    if not 0 <= position < len(result.sources):
        return set()
    ids = set(result.sources[position].split("+"))
    return {hit for chunk in result.retrieved if chunk.chunk_id in ids for hit in chunk.hits}


def correctness_statistic(partial_credit: float) -> Statistic:
    def statistic(results: Sequence[QuestionResult]) -> float | None:
        return mean(
            [verdict_score(r.verdict, partial_credit) for r in results if r.verdict is not None]
        )

    return statistic


def latencies(results: Sequence[QuestionResult]) -> list[float]:
    """Retrieval plus generation, for answers the LLM cache didn't serve."""
    return [
        r.retrieval_seconds + r.generator.seconds
        for r in results
        if r.generator is not None and not r.generator.cached
    ]


def generator_tokens(results: Sequence[QuestionResult]) -> list[float]:
    return [
        float(r.generator.input_tokens + r.generator.output_tokens)
        for r in results
        if r.generator is not None
        and r.generator.input_tokens is not None
        and r.generator.output_tokens is not None
    ]


def total_tokens(results: Sequence[QuestionResult], judge: bool) -> int:
    calls = [r.judge if judge else r.generator for r in results]
    return sum(
        (call.input_tokens or 0) + (call.output_tokens or 0) for call in calls if call is not None
    )


def answered(results: Sequence[QuestionResult]) -> list[QuestionResult]:
    """The questions that got an answer; a smoke run leaves the rest retrieval only."""
    return [result for result in results if result.generated]


def metric_rows(results: Sequence[QuestionResult], config: RunConfig) -> list[Row]:
    """Every headline metric with its bootstrap interval."""
    boot = config.bootstrap
    cutoff = config.rank_cutoff

    def interval(
        statistic: Statistic, n: int, over: Sequence[QuestionResult] = results
    ) -> Interval:
        found = bootstrap(over, statistic, boot.resamples, boot.confidence, boot.seed)
        return Interval(found.value, found.low, found.high, n)

    scored = len(with_evidence(results))
    generated = answered(results)
    answerable = sum(r.answerable for r in generated)
    rows = [
        Row(
            f"Recall@{k}",
            interval(retrieval_statistic(recall_score(k)), scored),
        )
        for k in config.recall_at
    ]
    rows += [
        Row(
            f"MRR@{cutoff}",
            interval(retrieval_statistic(lambda r: reciprocal_rank(hits(r), cutoff)), scored),
        ),
        Row(
            f"nDCG@{cutoff}",
            interval(
                retrieval_statistic(lambda r: ndcg_at(hits(r), r.evidence_count, cutoff)), scored
            ),
        ),
        Row(
            "Faithfulness",
            interval(faithfulness, sum(r.faithful is not None for r in generated), generated),
        ),
        Row(
            "Citation precision",
            interval(
                citation_precision,
                sum(any(c.supported is not None for c in r.citations) for r in generated),
                generated,
            ),
        ),
        Row("Citation recall", interval(citation_recall, len(with_evidence(generated)), generated)),
        Row(
            "Answer correctness (uncalibrated judge)",
            interval(
                correctness_statistic(config.partial_credit),
                sum(r.verdict is not None for r in generated),
                generated,
            ),
        ),
        Row(
            "Abstention precision",
            interval(
                abstention_statistic(abstention_precision),
                sum(r.abstained for r in generated),
                generated,
            ),
        ),
        Row(
            "Abstention recall",
            interval(
                abstention_statistic(abstention_recall), len(generated) - answerable, generated
            ),
        ),
        Row("Abstention F1", interval(abstention_f1, len(generated), generated)),
        Row(
            "False-refusal rate",
            interval(abstention_statistic(false_refusal_rate), answerable, generated),
        ),
    ]
    seconds = latencies(generated)
    tokens = generator_tokens(generated)
    searched = [r.retrieval_seconds for r in results]
    rows += [
        Row(
            "Retrieval latency p50",
            Interval(percentile(searched, 50), None, None, len(searched)),
            "seconds",
        ),
        Row(
            "Retrieval latency p95",
            Interval(percentile(searched, 95), None, None, len(searched)),
            "seconds",
        ),
        Row("Latency p50", Interval(percentile(seconds, 50), None, None, len(seconds)), "seconds"),
        Row("Latency p95", Interval(percentile(seconds, 95), None, None, len(seconds)), "seconds"),
        Row("Tokens per query, mean", Interval(mean(tokens), None, None, len(tokens)), "tokens"),
        Row(
            "Tokens per query, p95",
            Interval(percentile(tokens, 95), None, None, len(tokens)),
            "tokens",
        ),
        Row(
            "Tokens per query, max",
            Interval(max(tokens, default=None), None, None, len(tokens)),
            "tokens",
        ),
    ]
    agents = [float(r.agent.input_tokens + r.agent.output_tokens) for r in results if r.agent]
    if agents:
        rows.append(
            Row("Agent tokens per query", Interval(mean(agents), None, None, len(agents)), "tokens")
        )
    return rows


def failure_tag(result: QuestionResult, cutoff: int) -> str:
    """The error-analysis code the numbers can tell (§12.6), or `?` for the maintainer."""
    if result.generation_error:
        return "cut-off"
    if not result.answerable:
        return "A2" if not result.abstained else ""
    if result.abstained:
        return "A1"
    if result.evidence_count:
        rank = first_evidence_rank(hits(result))
        if rank is None:
            return "R1"
        if rank > cutoff:
            return "R2"
    return "?"


def failures(results: Sequence[QuestionResult]) -> list[QuestionResult]:
    """Answered questions not fully right: verdict below `yes`, or no verdict at all."""
    return [r for r in answered(results) if r.verdict != "yes"]


def render(meta: RunMeta, results: Sequence[QuestionResult], config: RunConfig) -> str:
    """The whole report as Markdown."""
    lines = [
        f"# Eval report: {meta.experiment or 'default'}, {meta.split} split",
        "",
        f"Run `{meta.run_id}`, started {meta.started_at}.",
        "",
        "## Metrics",
        "",
        f"{len(results)} of {meta.question_count} questions. Intervals: "
        f"{config.bootstrap.confidence:.0%} bootstrap, {config.bootstrap.resamples} resamples "
        "of questions. Retrieval is scored on answerable questions with gold evidence."
        + _answers_note(meta),
        "",
        "| Metric | Value | 95% interval | n |",
        "| --- | --- | --- | --- |",
    ]
    lines += [_row(row) for row in metric_rows(results, config)]
    lines += [
        "",
        "Latency counts only answers the LLM cache didn't serve, and includes any wait for "
        "the free plan's rate-limit retries. Eval run tokens: "
        f"generator {total_tokens(results, judge=False):,}, "
        f"judge {total_tokens(results, judge=True):,}.",
        "",
        "## Answer verdicts",
        "",
        "| Verdict | Questions |",
        "| --- | --- |",
    ]
    generated = answered(results)
    for verdict in ("yes", "partial", "no"):
        lines.append(f"| {verdict} | {sum(r.verdict == verdict for r in generated)} |")
    judge_errors = sum(r.verdict is None for r in generated)
    lines += [f"| no verdict (judge error) | {judge_errors} |", ""]
    lines += _by_category(results, config)
    lines += _failures(results, config.rank_cutoff)
    lines += _metadata(meta)
    return "\n".join(lines) + "\n"


def _answers_note(meta: RunMeta) -> str:
    if meta.retrieval_only:
        return " Retrieval only: no answers, so no answer metrics."
    if meta.smoke_ids:
        return f" Answers: the {len(meta.smoke_ids)} smoke questions only."
    return ""


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def _format(value: float | None, unit: str) -> str:
    if value is None:
        return "n/a"
    if unit == "seconds":
        return f"{value:.2f} s"
    if unit == "tokens":
        return f"{value:,.0f}"
    return f"{value:.3f}"


def _row(row: Row) -> str:
    interval = row.interval
    spread = (
        f"{_format(interval.low, row.unit)} to {_format(interval.high, row.unit)}"
        if interval.low is not None
        else "n/a"
    )
    return f"| {row.name} | {_format(interval.value, row.unit)} | {spread} | {interval.n} |"


def _by_category(results: Sequence[QuestionResult], config: RunConfig) -> list[str]:
    lines = [
        "## By category",
        "",
        f"| Category | Questions | Recall@{config.recall_at[-1]} | Answer correctness |",
        "| --- | --- | --- | --- |",
    ]
    k = config.recall_at[-1]
    for category in sorted({r.category or "none" for r in results}):
        group = [r for r in results if (r.category or "none") == category]
        recall = retrieval_statistic(recall_score(k))(group)
        correct = correctness_statistic(config.partial_credit)(group)
        lines.append(
            f"| {category} | {len(group)} | {_format(recall, 'share')} | "
            f"{_format(correct, 'share')} |"
        )
    return [*lines, ""]


def _failures(results: Sequence[QuestionResult], cutoff: int) -> list[str]:
    failed = failures(results)
    lines = [
        "## Failures for error analysis",
        "",
        f"{_count(len(failed), 'question')} with a verdict other than `yes`. "
        "The tag is what the numbers "
        "show (R1: no gold evidence retrieved; R2: retrieved below the cutoff; A1: false "
        "refusal; A2: answered a question with no answer; cut-off: the answer hit the output "
        "token limit); `?` is for the maintainer to tag.",
        "",
    ]
    if not failed:
        return [*lines, "None.", ""]
    lines += [
        "| Question | Category | Verdict | Tag | Judge notes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in failed:
        notes = (r.judge_error or r.generation_error or r.judge_notes).replace("|", "/")
        lines.append(
            f"| {r.id} | {r.category or ''} | {r.verdict or 'none'} | "
            f"{failure_tag(r, cutoff) or '?'} | {notes} |"
        )
    return [*lines, ""]


def _metadata(meta: RunMeta) -> list[str]:
    prompts = ", ".join(f"`{path}` ({digest[:12]})" for path, digest in meta.prompt_hashes.items())
    models = ", ".join(f"{role} `{model}`" for role, model in meta.models.items())
    return [
        "## Run metadata",
        "",
        f"- Commit: `{meta.git_sha}`" + (" (uncommitted changes)" if meta.git_dirty else ""),
        f"- Config hash: `{meta.config_hash[:12]}`; inputs hash: `{meta.inputs_hash[:12]}`",
        f"- Dataset: `{meta.dataset_path}`, version {meta.dataset_version}, "
        f"SHA-256 `{meta.dataset_sha256[:12]}`",
        f"- Models: {models}; embeddings `{meta.embedding_model}`",
        f"- Chunker: `{meta.chunker_version}`; retrieval depth {meta.retrieval_depth}, "
        f"top {meta.generator_top_k} sent to the generator",
        f"- Prompts: {prompts}",
    ]


def report_name(meta: RunMeta) -> str:
    """`2026-12-20-a1b2c3d-E0-dev.md`: date, commit, experiment, split (and `-retrieval`)."""
    commit = meta.git_sha[:7] + ("-dirty" if meta.git_dirty else "")
    mode = "-retrieval" if meta.retrieval_only else ""
    return f"{meta.started_at[:10]}-{commit}-{meta.experiment or 'default'}-{meta.split}{mode}.md"
