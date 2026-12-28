"""Generation: label the sources S1…Sn and ask the generator role (docs/design.md §8.6).

The prompt is a versioned file in `prompts/` (prompts as code). The gates around
it are in `pipeline.py` (§8.7).
"""

import re
from collections.abc import Iterator, Sequence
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


class StreamingClient(CompletionClient, Protocol):
    """A client that can also stream: text pieces, then the `Completion`."""

    def stream(
        self, role: str, messages: Sequence[ChatCompletionMessageParam]
    ) -> Iterator[str | Completion]: ...


@dataclass(frozen=True, slots=True)
class Answer:
    """The model's answer and the sources it was given, in label order."""

    text: str
    sources: list[RetrievedChunk]
    completion: Completion
    abstained: bool  # the model replied with the configured `no_answer` marker


# The prompt's own markers: a source or question that holds one could seem to end the block.
# In any case and with any space between the words, zero-width ones included.
_DELIMITERS = re.compile(r"\b(?:BEGIN|END)[\s\u200b-\u200d\u2060\ufeff]+SOURCES\b", re.IGNORECASE)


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
        content = _DELIMITERS.sub("", chunk.content)
        blocks.append(f"[{source_label(position)}] {heading}\n{content}")
    return "\n\n".join(blocks)


def build_prompt(
    template: str, question: str, chunks: Sequence[RetrievedChunk], dates: bool = False
) -> str:
    """Fill the prompt file. `str.replace`, not `format`: sources may contain braces."""
    return template.replace("{sources}", format_sources(chunks, dates)).replace(
        "{question}", _DELIMITERS.sub("", question).strip()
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
    messages = _messages(config, question, chunks, root, dates)
    return _answer(client.complete(config.role, messages), config, chunks)


def stream(
    client: StreamingClient,
    config: GenerationConfig,
    question: str,
    chunks: Sequence[RetrievedChunk],
    root: Path = Path(),
    dates: bool = False,
) -> Iterator[str | Answer]:
    """`generate`, streamed: the answer's text pieces, then the `Answer`. The first pieces
    are held back while they could still be the no-answer marker, so it is never shown."""
    held: str | None = ""  # None once the text can't be the marker any more
    for piece in client.stream(config.role, _messages(config, question, chunks, root, dates)):
        if not isinstance(piece, str):
            answer = _answer(piece, config, chunks)
            if held and not answer.abstained:
                yield held
            yield answer
            return
        if held is None:
            yield piece
            continue
        held += piece
        if not _may_be_marker(held, config.no_answer):
            yield held
            held = None


def _messages(
    config: GenerationConfig,
    question: str,
    chunks: Sequence[RetrievedChunk],
    root: Path,
    dates: bool,
) -> list[ChatCompletionMessageParam]:
    template = (root / config.prompt).read_text(encoding="utf-8")
    user: ChatCompletionMessageParam = {
        "role": "user",
        "content": build_prompt(template, question, chunks, dates),
    }
    if config.system_prompt is None:
        return [user]
    rules = (root / config.system_prompt).read_text(encoding="utf-8")
    return [{"role": "system", "content": rules}, user]


def _answer(
    completion: Completion, config: GenerationConfig, chunks: Sequence[RetrievedChunk]
) -> Answer:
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


def _may_be_marker(text: str, marker: str) -> bool:
    """Whether a reply that starts with `text` can still turn out to be the marker."""
    start = text.lstrip().lstrip("`").lstrip()
    return marker.startswith(start) or is_no_answer(start, marker)
