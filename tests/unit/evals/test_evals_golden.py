import json
from pathlib import Path
from typing import Any

import pytest

from verity_rag.config import GoldenConfig
from verity_rag.evals.golden import (
    GoldenRecord,
    check,
    count_test_questions,
    labelled,
    load_golden,
    normalize,
    propose_splits,
    quote_score,
    summary,
    template,
    write_jsonl,
)

CONFIG = GoldenConfig(
    path=Path("golden.jsonl"),
    seed_questions=Path("seeds.yaml"),
    dataset_version="v0",
    size=4,
    answerable=3,
    test_fraction=0.25,
    split_seed=1,
    synthetic_cap=0.5,
    quote_match=0.9,
)
PAGE = "24. (1) Where a member of the Fund, being a male, attains the age of fifty-five years"


def record(item_id: str, **fields: Any) -> GoldenRecord:
    values: dict[str, Any] = {
        "id": item_id,
        "question": "When can I claim?",
        "category": "factoid",
        "answerable": True,
        "gold_answer": "At 55 for men.",
        "evidence": [{"document": "epf-act", "page": 10, "quote": "attains the age of fifty-five"}],
        "difficulty": "easy",
        "source": "human",
        "split": "dev",
        "dataset_version": "v0",
    }
    values.update(fields)
    return GoldenRecord.model_validate(values)


def unanswerable(item_id: str, **fields: Any) -> GoldenRecord:
    values = {"category": "unanswerable", "answerable": False, "gold_answer": None, "evidence": []}
    return record(item_id, **{**values, **fields})


def valid_set() -> list[GoldenRecord]:
    return [record("q001"), record("q002"), record("q003", split="test"), unanswerable("q004")]


def pages(document: str, page: int) -> str | None:
    return PAGE if (document, page) == ("epf-act", 10) else None


def messages(problems: list[Any]) -> list[str]:
    return [str(problem) for problem in problems]


def test_a_valid_set_has_no_problems() -> None:
    assert check(valid_set(), CONFIG, pages) == []


def test_unlabelled_fields_are_listed() -> None:
    blank = GoldenRecord(id="q001", split="dev", dataset_version="v0")

    assert blank.missing_labels() == ["question", "category", "answerable", "difficulty", "source"]
    assert record("q002", gold_answer=None, evidence=[]).missing_labels() == [
        "gold_answer",
        "evidence",
    ]
    assert labelled([blank, record("q002")]) == 1


def test_labels_must_agree() -> None:
    rows = [
        record("q001"),
        record("q002", answerable=False),  # unanswerable but has a gold answer and evidence
        record("q003", split="test", category="unanswerable"),
        record("q004", category=None, answerable=False, gold_answer=None, evidence=[]),
    ]

    found = messages(check(rows, CONFIG))

    assert "q002: unanswerable, but has a gold answer or evidence" in found
    assert "q002: unanswerable, but category is factoid" in found
    assert "q003: category unanswerable, but answerable is true" in found


def test_out_of_scope_questions_are_not_answerable() -> None:
    rows = [
        record("q001"),
        unanswerable("q002", category="out_of_scope"),
        record("q003", split="test", category="out_of_scope"),
        unanswerable("q004"),
    ]

    found = messages(check(rows, CONFIG))

    assert not [message for message in found if message.startswith("q002")]
    assert "q003: category out_of_scope, but answerable is true" in found


def test_counts_ids_and_versions_are_checked() -> None:
    rows = [record("q001"), record("q001", dataset_version="v1"), record("q003")]

    found = messages(check(rows, CONFIG))

    assert "q001: duplicate ID" in found
    assert "q001: dataset_version is not v0" in found
    assert "3 questions, expected 4" in found
    assert "3 answerable, expected 3" not in found
    assert "0 test questions, expected 1" in found


def test_synthetic_share_is_capped() -> None:
    rows = [record(f"q00{n}", source="synthetic") for n in range(1, 4)] + [unanswerable("q004")]

    assert "3 synthetic questions, over the 50% cap" in messages(check(rows, CONFIG))


def test_quotes_must_be_on_their_page() -> None:
    wrong_page = {"document": "epf-act", "page": 11, "quote": "attains the age of fifty-five"}
    wrong_quote = {"document": "epf-act", "page": 10, "quote": "attains the age of sixty years"}
    rows = [record("q001", evidence=[wrong_page]), record("q002", evidence=[wrong_quote])]

    found = messages(check(rows, CONFIG, pages))

    assert "q001: no parsed page epf-act p. 11" in found
    assert any(line.startswith("q002: quote not found on epf-act p. 10") for line in found)
    assert messages(check(rows, CONFIG)) == messages(check(rows, CONFIG, None))


def test_quote_matching_forgives_case_spacing_and_small_slips() -> None:
    assert quote_score("ATTAINS  the age\nof fifty-five", PAGE) == 1.0
    assert quote_score("attains the age of fifty five years", PAGE) >= 0.9  # missing hyphen
    assert quote_score("attains the age of sixty years", PAGE) < 0.9
    assert quote_score("", PAGE) == 0.0
    assert normalize("\u201cA\u2019s\u201d \u2013 b") == '"a\'s" - b'


def test_load_reports_bad_lines(tmp_path: Path) -> None:
    path = tmp_path / "golden.jsonl"
    write_jsonl([record("q001")], path)
    with path.open("a", encoding="utf-8") as golden:
        golden.write("not json\n" + json.dumps({"id": "q002", "split": "train"}) + "\n")

    records, problems = load_golden(path)

    assert [r.id for r in records] == ["q001"]
    assert len(problems) == 2
    assert problems[0].message.startswith("line 2:")
    assert "split" in problems[1].message


def test_template_has_seeds_then_blank_slots_and_no_labels() -> None:
    seeds: list[dict[str, Any]] = [
        {"id": "seed-001", "question": "Q1?", "category": "multi-hop", "source_type": "faq",
         "source": "https://x"},
        {"id": "seed-002", "question": "Q2?", "category": "unanswerable",
         "source_type": "synthetic", "source": None},
    ]  # fmt: skip

    rows = template(seeds, CONFIG)

    assert [r.id for r in rows] == ["q001", "q002", "q003", "q004"]
    assert (rows[0].category, rows[0].source, rows[0].notes) == ("multi_hop", "faq-paraphrase",
                                                                  "from seed-001")  # fmt: skip
    assert rows[1].source == "synthetic"
    assert rows[3].question is None and rows[3].source == "human"
    assert all(r.answerable is None and r.gold_answer is None and not r.evidence for r in rows)
    assert all(r.difficulty is None for r in rows)
    assert sum(r.split == "test" for r in rows) == 1


def test_splits_are_proportional_per_group_and_reproducible() -> None:
    items = [(f"a{n}", "a") for n in range(10)] + [(f"b{n}", "b") for n in range(5)]

    first = propose_splits(items, 0.3, seed=7)
    again = propose_splits(list(reversed(items)), 0.3, seed=7)

    assert first == again
    assert sum(split == "test" for split in first.values()) == 5  # 4.5 rounds up
    assert sum(first[f"a{n}"] == "test" for n in range(10)) == 3
    assert sum(first[f"b{n}"] == "test" for n in range(5)) == 2


def test_test_share_rounds_half_up() -> None:
    assert [count_test_questions(n, 0.3) for n in (15, 50, 10)] == [5, 15, 3]


def test_summary_counts_fields() -> None:
    counts = summary(valid_set())

    assert counts["split"] == {"dev": 3, "test": 1}
    assert counts["answerable"] == {"False": 1, "True": 3}


def test_unknown_fields_and_bad_values_are_rejected() -> None:
    with pytest.raises(ValueError, match="colour"):
        record("q001", colour="red")
    with pytest.raises(ValueError, match="page"):
        record("q001", evidence=[{"document": "x", "page": 0, "quote": "y"}])
