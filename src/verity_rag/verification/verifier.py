"""The post-hoc support check (docs/design.md §8.7 gate 3): a small model decides, for
each (sentence, cited source) pair of an answer, whether the source supports it.

The prompt is a versioned file. A pair the model gives no decision on counts as
neither supported nor unsupported, so a bad reply never turns an answer into an
abstention by itself; it is recorded as an error.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import VerificationConfig
from verity_rag.generation.citations import CitationPair, citation_pairs, format_pairs
from verity_rag.llm import Completion

Check = Literal["supported", "partial", "unsupported"]
CHECKS: dict[str, Check] = {
    "supported": "supported",
    "partial": "partial",
    "unsupported": "unsupported",
}


class CompletionClient(Protocol):
    """The part of `LLMClient` the verifier uses."""

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion: ...


@dataclass(frozen=True, slots=True)
class Verification:
    """The verifier's decision on each pair of an answer."""

    pairs: list[CitationPair]
    checks: list[Check | None]  # one per pair; None: no decision
    completion: Completion | None
    error: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def unsupported_share(self) -> float:
        """Unsupported pairs over all pairs; 0 when the answer cites nothing."""
        if not self.pairs:
            return 0.0
        return sum(check == "unsupported" for check in self.checks) / len(self.pairs)


def verify(
    client: CompletionClient,
    config: VerificationConfig,
    question: str,
    answer: str,
    sources: str,
    root: Path = Path(),
) -> Verification:
    """Check every (sentence, cited source) pair; `sources` as the generator saw them."""
    pairs = citation_pairs(answer)
    if not pairs:
        return Verification([], [], None)
    template = (root / config.prompt).read_text(encoding="utf-8")
    prompt = (
        template.replace("{sources}", sources.strip())
        .replace("{question}", question.strip())
        .replace("{answer}", answer.strip())
        .replace("{pairs}", format_pairs(pairs))
    )
    completion = client.complete(config.role, [{"role": "user", "content": prompt}])
    try:
        decisions = _parse(completion.text)
    except ValueError as error:
        return Verification(pairs, [None] * len(pairs), completion, error=str(error))
    checks: list[Check | None] = []
    for number in range(1, len(pairs) + 1):
        checks.append(CHECKS.get(decisions.get(f"P{number}", "")))
    return Verification(pairs, checks, completion)


def _parse(text: str) -> dict[str, str]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match is None:
        raise ValueError("no JSON object in the verifier reply")
    try:
        found = json.loads(match.group(0))
    except json.JSONDecodeError as error:
        raise ValueError(f"unreadable verifier reply: {error.msg}") from error
    if not isinstance(found, dict):
        raise ValueError("the verifier reply is not a JSON object")
    return {str(key): str(value) for key, value in found.items()}
