"""Request and response bodies (docs/design.md §10). FastAPI builds /docs from them."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

MAX_QUESTION_CHARS = 1000  # design §14.2, LLM10; the web app's input has the same limit

Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS)
]
Verified = Literal["supported", "partial", "unsupported", "unchecked"]
SearchOnlyReason = Literal["generation_off", "daily_limit", "llm_unavailable"]

FeedbackReason = Literal[
    "wrong", "missing_citation", "should_have_answered", "should_have_refused", "other"
]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AskRequest(_Body):
    question: Question


class SearchRequest(_Body):
    question: Question


class Box(_Body):
    """Where a passage is on its page, in PDF points from the top left."""

    page: int
    x0: float
    y0: float
    x1: float
    y1: float


class SourceOut(_Body):
    """One passage, with what the citation viewer needs."""

    id: str  # "S1", the label answers cite
    chunk_id: str
    document_id: str
    document: str
    section: str | None
    page_start: int
    page_end: int
    effective_date: date | None
    url: str | None  # the official document
    text: str
    boxes: list[Box]


class SearchResponse(_Body):
    trace_id: str
    passages: list[SourceOut]
    degraded: list[str]


class FeedbackRequest(_Body):
    """A rating of one answer; sending another replaces it."""

    trace_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
    rating: Literal["up", "down"]
    reason: FeedbackReason | None = None
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class PageOut(_Body):
    """A page image. A passage's box is in PDF points: multiply by `scale` for pixels."""

    url: str  # stops working after a few minutes
    scale: float
    page: int
    page_count: int


class MetaEvent(_Body):
    """First event of /v1/ask."""

    trace_id: str
    mode: Literal["answer", "search_only"]
    reason: SearchOnlyReason | None
    sources: list[SourceOut]
    degraded: list[str]  # stages that were skipped, e.g. "rerank"


class TokenEvent(_Body):
    text: str


class SentenceOut(_Body):
    text: str
    citations: list[str]
    verified: Verified


class VerificationEvent(_Body):
    sentences: list[SentenceOut]


class UsageOut(_Body):
    input_tokens: int
    output_tokens: int


class ModelsOut(_Body):
    """The models behind one response; null for a step that didn't run."""

    embedding: str
    reranker: str | None
    generator: str | None
    verifier: str | None


class DoneEvent(_Body):
    """Last event of /v1/ask. When `abstained` is true, any streamed text is withdrawn."""

    trace_id: str
    mode: Literal["answer", "search_only"]
    reason: SearchOnlyReason | None
    abstained: bool
    gate: Literal["retrieval", "model", "verifier"] | None
    answer: str | None
    sentences: list[SentenceOut]
    sources: list[SourceOut]
    closest: list[SourceOut]  # the best-ranked passages, for a refusal or search-only mode
    models: ModelsOut
    usage: UsageOut | None
    latency_ms: int
    ttft_ms: int | None


class ErrorEvent(_Body):
    code: Literal["timeout", "internal"]
    message: str


Event = MetaEvent | TokenEvent | VerificationEvent | DoneEvent | ErrorEvent
EVENT_NAMES: dict[type[BaseModel], str] = {
    MetaEvent: "meta",
    TokenEvent: "token",
    VerificationEvent: "verification",
    DoneEvent: "done",
    ErrorEvent: "error",
}


def sse(event: Event) -> str:
    """One server-sent event (ADR-008). JSON has no raw newlines, so `data` is one line."""
    return f"event: {EVENT_NAMES[type(event)]}\ndata: {event.model_dump_json()}\n\n"
