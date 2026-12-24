"""An engine that needs no models, database or network."""

from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.api.engine import Engine, Found, _source
from verity_rag.api.schemas import DoneEvent, FeedbackRequest, PageOut, SourceOut
from verity_rag.config import DEFAULT_CONFIG_PATH, Settings, load_settings, merge
from verity_rag.llm import Completion, Usage
from verity_rag.retrieval.dense import RetrievedChunk

REPO_ROOT = Path(__file__).resolve().parents[3]


def chunk(number: int, score: float | None = 0.9) -> RetrievedChunk:
    return RetrievedChunk(
        f"id{number}",
        "leave-act",
        "Leave Act",
        f"Section {number}",
        number,
        number,
        f"Text of section {number}.",
        0.1,
        rerank_score=score,
    )


class ScriptedStream:
    """Streams the next scripted reply in small pieces, or raises the next exception."""

    def __init__(self, *replies: str | Exception) -> None:
        self.replies = list(replies)
        self.roles: list[str] = []

    def _next(self, role: str) -> str:
        self.roles.append(role)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        return Completion(role, "fake", self._next(role), "stop", Usage(100, 10), False)

    def stream(
        self, role: str, messages: Sequence[ChatCompletionMessageParam]
    ) -> Iterator[str | Completion]:
        text = self._next(role)
        for start in range(0, len(text), 4):
            yield text[start : start + 4]
        yield Completion(role, "fake", text, "stop", Usage(1000, 50), False)


class FakeEngine(Engine):
    """The real answering code over fixed chunks."""

    found: Found
    is_ready: bool
    answers_left: int
    recorded: list[tuple[str, DoneEvent]]
    rated: list[FeedbackRequest]

    def search(self, question: str, *, rewrite: bool = True) -> Found:
        return self.found

    def sources(self, chunks: Sequence[RetrievedChunk]) -> list[SourceOut]:
        box = {"page": 1, "x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}
        details: dict[str, Any] = {c.chunk_id: ([box], "https://example.gov/a.pdf") for c in chunks}
        return [_source(position, c, details) for position, c in enumerate(chunks, start=1)]

    def take_answer(self) -> bool:
        self.answers_left -= 1
        return self.answers_left >= 0

    def record(self, question: str, done: DoneEvent) -> None:
        self.recorded.append((question, done))

    def feedback(self, feedback: FeedbackRequest) -> bool:
        self.rated.append(feedback)
        return feedback.trace_id in {done.trace_id for _, done in self.recorded}

    def page(self, document_id: str, page: int, base_url: str) -> PageOut | None:
        if (document_id, page) != ("leave-act", 1):
            return None
        return PageOut(url=f"{base_url}page-images/leave-act/1", scale=1.5, page=1, page_count=1)

    def ready(self) -> bool:
        return self.is_ready

    def close(self) -> None:
        pass


def settings_with(**sections: dict[str, object]) -> Settings:
    base = load_settings(
        REPO_ROOT / DEFAULT_CONFIG_PATH, REPO_ROOT / "configs/experiments/E8-gate1.yaml"
    )
    return Settings.model_validate(merge(base.model_dump(mode="json"), sections))


def engine(*replies: str | Exception, **sections: dict[str, object]) -> FakeEngine:
    built = FakeEngine(
        settings=settings_with(**sections),
        pool=None,  # type: ignore[arg-type]  # never used: the fake overrides every query
        embedder=None,  # type: ignore[arg-type]
        client=ScriptedStream(*replies),
        count_tokens=lambda text: len(text.split()),
        root=REPO_ROOT,
    )
    built.found = Found([chunk(1), chunk(4), chunk(7), chunk(9)])
    built.is_ready = True
    built.answers_left = 100
    built.recorded = []
    built.rated = []
    return built
