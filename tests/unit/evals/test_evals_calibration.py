from typing import Any

import pytest

from verity_rag.evals.calibration import (
    SheetItem,
    SheetPair,
    SheetSource,
    agreements,
    cohen_kappa,
    half,
    render_calibration,
    sheet_items,
)
from verity_rag.evals.judge import Judgement
from verity_rag.evals.run import QuestionResult, RetrievedRecord, RunMeta
from verity_rag.generation.citations import CitationPair
from verity_rag.retrieval.dense import RetrievedChunk

META = RunMeta.model_construct(run_id="E0-dev-a1b2c3d-12345678")


def result(item_id: str, **fields: Any) -> QuestionResult:
    retrieved = [
        RetrievedRecord(
            chunk_id=f"c{rank}",
            source_id="act",
            page_start=rank,
            page_end=rank,
            distance=0.1,
            hits=[],
        )
        for rank in (1, 2, 3)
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
        "generator": None,
        "verdict": "yes",
        "judge_notes": "",
        "judge_error": None,
        "judge": None,
    }
    return QuestionResult.model_validate(values | fields)


def test_kappa_is_one_for_full_agreement_and_zero_at_chance() -> None:
    assert cohen_kappa(["yes", "no", "yes"], ["yes", "no", "yes"]) == 1.0
    # observed 0.5, expected 0.5 (each rater says yes half the time)
    assert cohen_kappa(["yes", "yes", "no", "no"], ["yes", "no", "yes", "no"]) == 0.0
    assert cohen_kappa(["yes", "yes", "no", "no"], ["yes", "yes", "yes", "no"]) == pytest.approx(
        0.5
    )
    assert cohen_kappa([], []) is None
    assert cohen_kappa(["yes", "yes"], ["yes", "yes"]) is None  # chance agreement is 1
    with pytest.raises(ValueError, match="same items"):
        cohen_kappa(["yes"], [])


def item(correct: str, faithful: str, *supported: str) -> SheetItem:
    pairs = [
        SheetPair.model_validate({"sentence": f"s{n}", "label": "S1", "supported": s})
        for n, s in enumerate(supported)
    ]
    return SheetItem.model_validate(
        {
            "id": "c001",
            "run_id": "r",
            "question_id": "q1",
            "question": "q",
            "gold_answer": "g",
            "answer": "a",
            "sources": [],
            "pairs": [pair.model_dump() for pair in pairs],
            "correct": correct,
            "faithful": faithful,
        }
    )


def judged(verdict: str, faithful: str | None, *supported: str | None) -> Judgement:
    pairs = [CitationPair(f"s{n}", "S1") for n in range(len(supported))]
    return Judgement(verdict, "", None, faithful=faithful, pairs=pairs, supported=list(supported))  # type: ignore[arg-type]


def test_agreements_pair_hand_labels_with_the_judge_per_criterion() -> None:
    items = [item("yes", "yes", "yes", "no"), item("partial", "no", "yes")]
    judgements = [judged("yes", "yes", "yes", "yes"), judged("no", None, None)]

    correct, faithful, citation = agreements(items, judgements)

    assert correct.pairs == [("yes", "yes"), ("partial", "no")]
    assert (faithful.pairs, faithful.undecided) == ([("yes", "yes")], 1)
    assert (citation.pairs, citation.undecided) == ([("yes", "yes"), ("no", "yes")], 1)
    assert citation.observed == 0.5
    report = render_calibration([correct, faithful, citation], 2, "judge-model", "j.md", 0.7)
    assert "| correct | 2 | 50% | 0.33 | no | 0 |" in report  # (0.5 - 0.25) / 0.75
    assert "| partial | 0 | 0 | 1 |" in report  # hand partial, judge no


def test_a_sheet_item_is_labelled_only_when_every_field_is() -> None:
    assert item("yes", "yes", "yes").labelled
    blank = item("yes", "yes", "yes").model_copy(update={"faithful": None})
    assert not blank.labelled


def test_the_sheet_takes_answered_questions_with_their_sources() -> None:
    answered = result("q1", answer="Ten days [S2].")
    declined = result("q2", abstained=True)
    no_answer = result("q3", answerable=False)
    chunks = {
        f"c{rank}": RetrievedChunk(f"c{rank}", "act", "Act", None, rank, rank, f"text {rank}", None)
        for rank in (1, 2)
    }

    items = sheet_items(
        META,
        [answered, declined, no_answer],
        {"q1": ("How long?", "Ten days."), "q2": ("x", "y"), "q3": ("x", "y")},
        lambda ids: {i: chunks[i] for i in ids if i in chunks},
        top_k=2,
        start=7,
    )

    [first] = items
    assert (first.id, first.question, first.gold_answer) == ("c007", "How long?", "Ten days.")
    assert [source.label for source in first.sources] == ["S1", "S2"]
    assert first.sources[1].content == "text 2"
    assert [(pair.sentence, pair.label, pair.supported) for pair in first.pairs] == [
        ("Ten days", "S2", None)
    ]
    assert isinstance(first.sources[0], SheetSource)
    assert isinstance(answered, QuestionResult) and isinstance(
        answered.retrieved[0], RetrievedRecord
    )


def test_half_is_stable_and_splits_the_questions_about_evenly() -> None:
    halves = {f"q{number:03d}": half(f"q{number:03d}", 110) for number in range(1, 151)}

    assert halves == {question: half(question, 110) for question in halves}
    assert 60 <= list(halves.values()).count("measure") <= 90


def test_report_names_the_half_it_was_measured_on() -> None:
    report = render_calibration([], 48, "judge", "judge_v3.md", 0.7, "measure")

    assert "on 48 answers" in report
    assert "the sheet's `measure` half" in report
