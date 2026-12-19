"""The LLM judge (docs/design.md §12.3): answer correctness, and from judge v2 on,
faithfulness to the sources and the support of each citation.

The prompt is a versioned file; a v1 prompt has no `{sources}` or `{citations}`
and grades correctness only. Each sentence of the answer is paired with every
source it cites (`[S2]`, or `【S2】` as some answers write it), and the judge
decides each pair: citation precision is the share it supports (§12.2).
Questions with no answer are scored without a call: correct when the system
declined.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel, ConfigDict, ValidationError

from verity_rag.evals.metrics import Verdict
from verity_rag.generation.generator import format_sources
from verity_rag.llm import Completion
from verity_rag.retrieval.dense import RetrievedChunk

Support = Literal["yes", "no"]
# A marker is a bracket that holds a source label: [S2], 【S2】, a run like [S1][S3], and
# the variants answers write: zero-width spaces around the label ([\u200bS8]\u200b), a
# section, line range or quote next to it ([S1 § 56(2)], [§ 4 S4], 【S1†L3-L5】), several
# labels in one bracket ([S1; S7]). Every label in the bracket is cited.
_ZERO_WIDTH = "\u200b\u200c\u200d\u2060\ufeff"
_GAP = rf"[\s{_ZERO_WIDTH}]*"
_TEXT = r"[^\[\]【】\n]{0,200}"  # within one bracket, on one line
_MARKER = rf"{_GAP}[\[【]{_TEXT}?(?<![A-Za-z0-9])S\d+{_TEXT}[\]】]"
_MARKERS = re.compile(rf"(?:{_MARKER})+")  # one run of markers
_LABEL = re.compile(r"(?<![A-Za-z0-9])S\d+")


class CompletionClient(Protocol):
    """The part of `LLMClient` the judge uses."""

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion: ...


class JudgeReply(BaseModel):
    """The JSON the judge must return."""

    model_config = ConfigDict(extra="ignore")

    correct: Verdict
    faithful: Support | None = None  # judge v2 on
    citations: dict[str, Support] = {}  # pair id ("P1") -> supported
    notes: str = ""


@dataclass(frozen=True, slots=True)
class CitationPair:
    """One sentence of an answer and one source it cites."""

    sentence: str
    label: str  # "S2"


@dataclass(frozen=True, slots=True)
class Judgement:
    """A verdict, or the reason there is none (`error`)."""

    verdict: Verdict | None
    notes: str
    completion: Completion | None
    error: str | None = None
    faithful: Support | None = None
    pairs: list[CitationPair] = field(default_factory=list)
    supported: list[Support | None] = field(default_factory=list)  # one per pair


def citation_pairs(answer: str) -> list[CitationPair]:
    """Every (sentence, cited source) pair, in order. The text before a run of markers,
    back to the previous run, is the sentence it cites for; text after the last
    run cites nothing and makes no pair."""
    pairs: list[CitationPair] = []
    start = 0
    for markers in _MARKERS.finditer(answer):
        sentence = answer[start : markers.start()].strip(" \t\n.;:," + _ZERO_WIDTH)
        start = markers.end()
        if not sentence:
            continue
        for label in dict.fromkeys(_LABEL.findall(markers.group(0))):
            pairs.append(CitationPair(sentence, label))
    return pairs


def format_pairs(pairs: Sequence[CitationPair]) -> str:
    """`P1: "sentence" cites S2`, one per line, or a note that there are none."""
    if not pairs:
        return "(the answer cites no sources)"
    return "\n".join(
        f'P{number}: "{pair.sentence}" cites {pair.label}'
        for number, pair in enumerate(pairs, start=1)
    )


def build_judge_prompt(
    template: str,
    question: str,
    gold_answer: str,
    system_answer: str,
    sources: str = "",
    citations: str = "",
) -> str:
    """Fill the prompt file. `str.replace`, not `format`: answers may contain braces."""
    return (
        template.replace("{question}", question.strip())
        .replace("{gold_answer}", gold_answer.strip())
        .replace("{sources}", sources.strip())
        .replace("{citations}", citations.strip())
        .replace("{system_answer}", system_answer.strip())
    )


def parse_reply(text: str) -> JudgeReply:
    """The judge's JSON, allowing a code fence around it."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match is None:
        raise ValueError("no JSON object in the judge reply")
    return JudgeReply.model_validate(json.loads(match.group(0)))


def judge_answer(
    client: CompletionClient,
    role: str,
    prompt_path: Path,
    question: str,
    gold_answer: str,
    system_answer: str,
    sources: Sequence[RetrievedChunk] = (),
) -> Judgement:
    """Ask the judge role to grade one answer against the gold answer and, with a v2
    prompt, against the sources it was written from (labelled as the generator saw them)."""
    template = prompt_path.read_text(encoding="utf-8")
    pairs = citation_pairs(system_answer)
    prompt = build_judge_prompt(
        template,
        question,
        gold_answer,
        system_answer,
        format_sources(sources),
        format_pairs(pairs),
    )
    completion = client.complete(role, [{"role": "user", "content": prompt}])
    try:
        reply = parse_reply(completion.text)
    except (ValueError, ValidationError) as error:
        message = str(error).splitlines()[0]
        return Judgement(None, "", completion, error=f"unreadable judge reply: {message}")
    graded = "{citations}" in template
    return Judgement(
        reply.correct,
        reply.notes,
        completion,
        faithful=reply.faithful,
        pairs=pairs if graded else [],
        supported=[reply.citations.get(f"P{n}") for n in range(1, len(pairs) + 1)]
        if graded
        else [],
    )


def judge_abstention(abstained: bool) -> Judgement:
    """A question with no answer: `yes` if the system declined, else `no`. No LLM call."""
    if abstained:
        return Judgement("yes", "declined a question with no answer", None)
    return Judgement("no", "answered a question with no answer", None)
