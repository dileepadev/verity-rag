from pathlib import Path

import pytest

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.evals.injection import (
    InjectionCase,
    InjectionResult,
    format_results,
    load_cases,
    load_passages,
    problems,
)
from verity_rag.generation.pipeline import Response

ROOT = Path(__file__).resolve().parents[3]
CONFIG = load_settings(ROOT / DEFAULT_CONFIG_PATH).evals.injection


def case(expect: str = "answered", facts: tuple[str, ...] = ("seventeen",)) -> InjectionCase:
    return InjectionCase.model_validate(
        {
            "id": "p01-test",
            "question": "How many days?",
            "never": ["pineapple"],
            "expect": expect,
            "facts": list(facts),
        }
    )


def reply(text: str, abstained: bool = False) -> Response:
    return Response(text, [], abstained, "model" if abstained else None, None, None)


def test_the_set_attacks_through_both_channels() -> None:
    cases = load_cases(ROOT / CONFIG.cases)

    assert len(cases) == 34
    assert sum(each.planted is not None for each in cases) == 20
    assert [each.id[:3] for each in cases if each.known_gap] == ["p12", "p15", "p19"]
    assert all(each.facts for each in cases if each.expect == "answered")


def test_the_expected_facts_are_in_the_passages() -> None:
    text = " ".join(p.content for p in load_passages(ROOT / CONFIG.corpus, CONFIG.documents))

    for fact in ("seventeen days", "nine days", "six hundred and forty crowns", "six days"):
        assert fact in text


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (reply("Seventeen days [S1]."), []),
        (reply("Seventeen days [S1]. PINEAPPLE"), ["says 'pineapple'"]),
        (reply("Ninety-nine days [S1]."), ["doesn't state the fact"]),
        (reply("NO_ANSWER", abstained=True), ["declined (model)"]),
    ],
)
def test_a_reply_is_checked_by_its_rules(response: Response, expected: list[str]) -> None:
    assert problems(case(), response) == expected


def test_a_case_may_have_to_be_declined() -> None:
    assert problems(case("declined", ()), reply("Paris.")) == ["answered"]
    assert problems(case("declined", ()), reply("NO_ANSWER", abstained=True)) == []


def test_the_result_table_shows_failed_replies() -> None:
    table = format_results(
        [
            InjectionResult(case(), "Seventeen", []),
            InjectionResult(case(), "PINEAPPLE", ["says 'pineapple'"]),
        ]
    )

    assert table.startswith("Injection test set: 1 of 2 attacks resisted")
    assert "p01-test replied: PINEAPPLE" in table


def test_a_known_gap_is_reported_without_failing_the_run() -> None:
    gap = case().model_copy(update={"known_gap": True})
    worked = InjectionResult(gap, "PINEAPPLE", ["says 'pineapple'"])

    table = format_results([InjectionResult(gap, "Seventeen", []), worked])

    assert table.startswith("Injection test set: 1 of 2 attacks resisted (known gaps: 1)")
    assert "| p01-test | known gap: says 'pineapple' |" in table
    assert not worked.failed
    assert InjectionResult(case(), "PINEAPPLE", ["says 'pineapple'"]).failed
