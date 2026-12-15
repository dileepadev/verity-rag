"""Token usage, taken from each response's `usage` field and never estimated."""

from dataclasses import asdict, dataclass
from typing import Any

from openai.types import CompletionUsage


@dataclass(frozen=True, slots=True)
class Usage:
    """Tokens one LLM call used, as the provider reported them."""

    input_tokens: int
    output_tokens: int
    reasoning_tokens: int | None = None  # part of output_tokens, when reported

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @classmethod
    def from_completion_usage(cls, usage: CompletionUsage) -> "Usage":
        details = usage.completion_tokens_details
        return cls(
            input_tokens=usage.prompt_tokens,
            output_tokens=usage.completion_tokens,
            reasoning_tokens=details.reasoning_tokens if details else None,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Usage":
        return cls(
            input_tokens=int(data["input_tokens"]),
            output_tokens=int(data["output_tokens"]),
            reasoning_tokens=data.get("reasoning_tokens"),
        )
