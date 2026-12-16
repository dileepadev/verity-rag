import math

import pytest

from verity_rag.evals.golden import Evidence
from verity_rag.evals.metrics import (
    abstention_precision,
    abstention_recall,
    bootstrap,
    evidence_hits,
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
from verity_rag.retrieval.dense import RetrievedChunk

EVIDENCE = [
    Evidence(document="epf-act", page=10, quote="attains the age of fifty-five years"),
    Evidence(document="epf-act", page=11, quote="attains the age of fifty years"),
]


def chunk(source: str, start: int, end: int, content: str) -> RetrievedChunk:
    return RetrievedChunk("c", source, "EPF Act", None, start, end, content, 0.2)


def test_a_chunk_contains_evidence_from_the_same_document_page_and_quote() -> None:
    text = "a male member who attains the age of fifty-five years may withdraw"

    assert evidence_hits(chunk("epf-act", 9, 10, text), EVIDENCE, 0.9) == [0]


@pytest.mark.parametrize(
    ("source", "start", "end"),
    [("etf-act", 10, 10), ("epf-act", 11, 12)],
    ids=["other document", "pages without the evidence page"],
)
def test_a_chunk_from_elsewhere_contains_no_evidence(source: str, start: int, end: int) -> None:
    text = "attains the age of fifty-five years"

    assert evidence_hits(chunk(source, start, end, text), EVIDENCE, 0.9) == []


def test_a_chunk_without_the_quote_contains_no_evidence() -> None:
    assert evidence_hits(chunk("epf-act", 10, 10, "the Fund is managed"), EVIDENCE, 0.9) == []


def test_recall_counts_distinct_evidence_items_in_the_top_k() -> None:
    hits = [[], [0], [0], [], [1]]

    assert recall_at(hits, 2, 2) == 0.5
    assert recall_at(hits, 2, 5) == 1.0


def test_reciprocal_rank_is_one_over_the_first_hit_within_the_cutoff() -> None:
    assert reciprocal_rank([[], [], [1]], 10) == pytest.approx(1 / 3)
    assert reciprocal_rank([[], [], [1]], 2) == 0.0


def test_ndcg_is_one_when_the_evidence_comes_first() -> None:
    assert ndcg_at([[0], [1], []], 2, 10) == pytest.approx(1.0)


def test_ndcg_by_hand() -> None:
    # Gains at ranks 2 and 3; ideal gains at ranks 1 and 2.
    expected = (1 / math.log2(3) + 1 / math.log2(4)) / (1 + 1 / math.log2(3))

    assert ndcg_at([[], [0], [1]], 2, 10) == pytest.approx(expected)


def test_ndcg_counts_repeated_evidence_once() -> None:
    assert ndcg_at([[0], [0], [0]], 1, 10) == pytest.approx(1.0)


def test_first_evidence_rank() -> None:
    assert first_evidence_rank([[], [], [1]]) == 3
    assert first_evidence_rank([[], []]) is None


def test_abstention_rates() -> None:
    answerable = [True, True, True, False, False]
    abstained = [False, True, False, True, False]

    assert abstention_precision(answerable, abstained) == 0.5
    assert abstention_recall(answerable, abstained) == 0.5
    assert false_refusal_rate(answerable, abstained) == pytest.approx(1 / 3)


def test_abstention_rates_are_undefined_without_cases() -> None:
    assert abstention_precision([True], [False]) is None
    assert abstention_recall([True], [True]) is None
    assert false_refusal_rate([False], [True]) is None


def test_f1() -> None:
    assert f1(0.5, 1.0) == pytest.approx(2 / 3)
    assert f1(0.0, 0.0) == 0.0
    assert f1(None, 1.0) is None


def test_verdict_scores() -> None:
    assert [verdict_score(v, 0.5) for v in ("yes", "partial", "no")] == [1.0, 0.5, 0.0]


def test_mean_and_percentile() -> None:
    assert mean([]) is None
    assert percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.5
    assert percentile([1.0, 2.0, 3.0, 4.0], 100) == 4.0
    assert percentile([], 95) is None


def test_bootstrap_is_reproducible_and_brackets_the_value() -> None:
    values = [0.0, 1.0] * 20

    first = bootstrap(values, mean, 500, 0.95, seed=7)
    second = bootstrap(values, mean, 500, 0.95, seed=7)

    assert first == second
    assert first.value == 0.5
    assert first.low is not None and first.high is not None
    assert first.low < 0.5 < first.high
    assert first.n == 40


def test_bootstrap_of_constant_values_has_no_spread() -> None:
    interval = bootstrap([1.0] * 10, mean, 100, 0.95, seed=1)

    assert (interval.low, interval.value, interval.high) == (1.0, 1.0, 1.0)


def test_bootstrap_of_an_undefined_statistic() -> None:
    interval = bootstrap([], mean, 100, 0.95, seed=1)

    assert interval.value is None
    assert interval.low is None
