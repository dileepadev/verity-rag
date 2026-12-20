"""Generation: label the sources S1…Sn and ask the generator role (docs/design.md §8.6).

The prompt is a versioned file in `prompts/` (prompts as code). The gates around
it are in `pipeline.py` (§8.7).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import GenerationConfig
from verity_rag.llm import Completion
from verity_rag.retrieval.dense import RetrievedChunk


class CompletionClient(Protocol):
    """The part of `LLMClient` the generator uses."""

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion: ...


@dataclass(frozen=True, slots=True)
class Answer:
    """The model's answer and the sources it was given, in label order."""

    text: str
    sources: list[RetrievedChunk]
    completion: Completion
    abstained: bool  # the model replied with the configured `no_answer` marker


def source_label(position: int) -> str:
    """The marker the model cites: 1 → `S1`."""
    return f"S{position}"


def pages(chunk: RetrievedChunk) -> str:
    """`p. 4` or `pp. 4-5`."""
    if chunk.page_start == chunk.page_end:
        return f"p. {chunk.page_start}"
    return f"pp. {chunk.page_start}-{chunk.page_end}"


def format_sources(chunks: Sequence[RetrievedChunk], dates: bool = False) -> str:
    """Each source with its label, title, section path and pages (and, with `dates`, the
    date the document came into force), then its text."""
    blocks = []
    for position, chunk in enumerate(chunks, start=1):
        in_force = (
            f"in force from {chunk.effective_date.isoformat()}"
            if dates and chunk.effective_date
            else None
        )
        heading = " | ".join(
            part for part in (chunk.title, chunk.section_path, pages(chunk), in_force) if part
        )
        blocks.append(f"[{source_label(position)}] {heading}\n{chunk.content}")
    return "\n\n".join(blocks)


def build_prompt(
    template: str, question: str, chunks: Sequence[RetrievedChunk], dates: bool = False
) -> str:
    """Fill the prompt file. `str.replace`, not `format`: sources may contain braces."""
    return template.replace("{sources}", format_sources(chunks, dates)).replace(
        "{question}", question.strip()
    )


def generate(
    client: CompletionClient,
    config: GenerationConfig,
    question: str,
    chunks: Sequence[RetrievedChunk],
    root: Path = Path(),
    dates: bool = False,
) -> Answer:
    """Ask the configured role to answer from the given chunks."""
    template = (root / config.prompt).read_text(encoding="utf-8")
    prompt = build_prompt(template, question, chunks, dates)
    completion = client.complete(config.role, [{"role": "user", "content": prompt}])
    text = completion.text.strip()
    return Answer(
        text=text,
        sources=list(chunks),
        completion=completion,
        abstained=is_no_answer(text, config.no_answer),
    )


def is_no_answer(text: str, marker: str) -> bool:
    """True when the whole reply is the marker, allowing code quotes and a full stop."""
    return text.strip().strip("`").strip().rstrip(".") == marker
