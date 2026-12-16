"""The answer-correctness judge (docs/design.md §12.3), not yet calibrated (#20).

The prompt is a versioned file. Questions with no answer are scored without a
call: correct when the system declined.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from openai.types.chat import ChatCompletionMessageParam
from pydantic import BaseModel, ConfigDict, ValidationError

from verity_rag.evals.metrics import Verdict
from verity_rag.llm import Completion


class CompletionClient(Protocol):
    """The part of `LLMClient` the judge uses."""

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion: ...


class JudgeReply(BaseModel):
    """The JSON the judge must return."""

    model_config = ConfigDict(extra="ignore")

    correct: Verdict
    notes: str = ""


@dataclass(frozen=True, slots=True)
class Judgement:
    """A verdict, or the reason there is none (`error`)."""

    verdict: Verdict | None
    notes: str
    completion: Completion | None
    error: str | None = None


def build_judge_prompt(template: str, question: str, gold_answer: str, system_answer: str) -> str:
    """Fill the prompt file. `str.replace`, not `format`: answers may contain braces."""
    return (
        template.replace("{question}", question.strip())
        .replace("{gold_answer}", gold_answer.strip())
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
) -> Judgement:
    """Ask the judge role to grade one answer against the gold answer."""
    template = prompt_path.read_text(encoding="utf-8")
    prompt = build_judge_prompt(template, question, gold_answer, system_answer)
    completion = client.complete(role, [{"role": "user", "content": prompt}])
    try:
        reply = parse_reply(completion.text)
    except (ValueError, ValidationError) as error:
        message = str(error).splitlines()[0]
        return Judgement(None, "", completion, error=f"unreadable judge reply: {message}")
    return Judgement(reply.correct, reply.notes, completion)


def judge_abstention(abstained: bool) -> Judgement:
    """A question with no answer: `yes` if the system declined, else `no`. No LLM call."""
    if abstained:
        return Judgement("yes", "declined a question with no answer", None)
    return Judgement("no", "answered a question with no answer", None)
