from collections.abc import Sequence
from pathlib import Path

import pytest
from openai.types.chat import ChatCompletionMessageParam

from verity_rag.evals.judge import (
    build_judge_prompt,
    citation_pairs,
    format_pairs,
    judge_abstention,
    judge_answer,
    parse_reply,
)
from verity_rag.llm import Completion, Usage
from verity_rag.retrieval.dense import RetrievedChunk

REPO_ROOT = Path(__file__).resolve().parents[3]
PROMPT = REPO_ROOT / "evals/judges/judge_v1.md"


class FakeClient:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls: list[tuple[str, Sequence[ChatCompletionMessageParam]]] = []

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        self.calls.append((role, messages))
        return Completion(role, "judge-model", self.text, "stop", Usage(100, 20), cached=False)


def test_the_prompt_gets_the_question_and_both_answers() -> None:
    template = PROMPT.read_text(encoding="utf-8")

    prompt = build_judge_prompt(template, "How many days?", "Ten {days}.", " Ten days [S1]. ")

    assert "## Question\n\nHow many days?" in prompt
    assert "## Gold answer\n\nTen {days}." in prompt
    assert "## System answer\n\nTen days [S1]." in prompt
    assert "{question}" not in prompt


@pytest.mark.parametrize(
    "text",
    [
        '{"correct": "partial", "notes": "misses the exception"}',
        '```json\n{"correct": "partial", "notes": "misses the exception"}\n```',
        'Here it is: {"correct": "partial", "notes": "misses the exception", "extra": 1}',
    ],
)
def test_the_reply_is_read_with_or_without_a_fence(text: str) -> None:
    reply = parse_reply(text)

    assert (reply.correct, reply.notes) == ("partial", "misses the exception")


def test_judging_asks_the_judge_role() -> None:
    client = FakeClient('{"correct": "yes", "notes": "matches"}')

    judgement = judge_answer(client, "judge", PROMPT, "Q?", "Gold.", "Answer.")

    assert client.calls[0][0] == "judge"
    assert judgement.verdict == "yes"
    assert judgement.notes == "matches"
    assert judgement.error is None


@pytest.mark.parametrize("text", ["I think it is right.", '{"correct": "maybe"}'])
def test_an_unreadable_reply_is_an_error_not_a_verdict(text: str) -> None:
    judgement = judge_answer(FakeClient(text), "judge", PROMPT, "Q?", "Gold.", "Answer.")

    assert judgement.verdict is None
    assert judgement.error is not None
    assert judgement.error.startswith("unreadable judge reply")


def test_a_question_with_no_answer_is_scored_without_a_call() -> None:
    assert judge_abstention(abstained=True).verdict == "yes"
    assert judge_abstention(abstained=False).verdict == "no"
    assert judge_abstention(abstained=True).completion is None


def test_each_sentence_is_paired_with_every_source_it_cites() -> None:
    answer = "A man retires at 55 [S1]. A woman at 50 [S1][S3]. Ask 【S2】. Uncited end."

    pairs = citation_pairs(answer)

    assert [(pair.sentence, pair.label) for pair in pairs] == [
        ("A man retires at 55", "S1"),
        ("A woman at 50", "S1"),
        ("A woman at 50", "S3"),
        ("Ask", "S2"),
    ]
    assert citation_pairs("No citations.") == []
    assert format_pairs(pairs[:1]) == 'P1: "A man retires at 55" cites S1'
    assert format_pairs([]) == "(the answer cites no sources)"


def test_judge_v2_grades_faithfulness_and_each_citation() -> None:
    reply = '{"correct": "partial", "faithful": "no", "citations": {"P1": "yes"}, "notes": "x"}'
    client = FakeClient(reply)
    source = RetrievedChunk("c1", "act", "Wages Act", "Section 5", 3, 3, "Leave is ten days.", 0.1)

    judgement = judge_answer(
        client,
        "judge",
        REPO_ROOT / "evals/judges/judge_v2.md",
        "How much leave?",
        "Ten days.",
        "Ten days [S1]. Paid [S1][S2].",
        [source],
    )

    prompt = str(client.calls[0][1][0]["content"])
    assert "[S1] Wages Act | Section 5 | p. 3\nLeave is ten days." in prompt
    assert 'P3: "Paid" cites S2' in prompt
    assert (judgement.verdict, judgement.faithful) == ("partial", "no")
    assert [pair.label for pair in judgement.pairs] == ["S1", "S1", "S2"]
    assert judgement.supported == ["yes", None, None]  # the judge skipped P2 and P3


def test_judge_v1_grades_correctness_only() -> None:
    judgement = judge_answer(
        FakeClient('{"correct": "yes"}'), "judge", PROMPT, "q", "gold", "Ten days [S1]."
    )

    assert (judgement.verdict, judgement.faithful, judgement.pairs) == ("yes", None, [])
