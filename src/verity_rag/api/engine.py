"""The pipeline behind the API: the loaded models, a connection pool and the LLM client.

Models run one request at a time: the instance has about 2 vCPU (docs/design.md §17.3),
so two at once would only slow both down.
"""

import logging
import os
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg
from psycopg_pool import ConnectionPool, PoolTimeout

from verity_rag.api.limits import take_answer
from verity_rag.api.records import page_count, save_feedback, save_query
from verity_rag.api.schemas import (
    Box,
    DoneEvent,
    FeedbackRequest,
    PageOut,
    SearchOnlyReason,
    SourceOut,
)
from verity_rag.config import (
    DEFAULT_CONFIG_PATH,
    ApiConfig,
    Settings,
    config_hash,
    load_settings,
)
from verity_rag.db.session import connection_pool
from verity_rag.generation.generator import StreamingClient, source_label
from verity_rag.generation.pipeline import (
    Response,
    Sources,
    Token,
    confident,
    stream_response,
)
from verity_rag.ingest.embed import Embedder
from verity_rag.pages import PageStore, page_store
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.rerank import Reranker
from verity_rag.retrieval.rewrite import Rewriter
from verity_rag.retrieval.search import retrieve

logger = logging.getLogger(__name__)

# What a deployment can set without a new image: environment variable → `api` field.
ENV_OVERRIDES = {
    "GENERATION_ENABLED": "generation_enabled",
    "DAILY_REQUEST_LIMIT": "daily_request_limit",
    "ALLOWED_ORIGINS": "allowed_origins",
    "TRUSTED_PROXIES": "trusted_proxies",
}
PAGE_STORE_ENV = "PAGE_STORE"


@dataclass(frozen=True, slots=True)
class Found:
    """Retrieved chunks, best first, and the stages that were skipped."""

    chunks: list[RetrievedChunk]
    degraded: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Engine:
    """Everything a request needs; built once at startup."""

    settings: Settings
    pool: ConnectionPool[psycopg.Connection]
    embedder: Embedder
    client: StreamingClient
    count_tokens: Callable[[str], int]
    reranker: Reranker | None = None
    rewriter: Rewriter | None = None
    pages: PageStore | None = None
    root: Path = Path()
    _models: threading.Lock = field(default_factory=threading.Lock)

    def search(self, question: str, *, rewrite: bool = True) -> Found:
        """The chunks sent to the generator. If the reranker fails, they come in fused
        order instead (docs/design.md §18)."""
        top_k = self.settings.retrieval.dense_top_k
        rewriter = self.rewriter if rewrite else None
        with self.pool.connection() as connection, self._models:
            if self.reranker is not None:
                try:
                    return Found(
                        self._retrieve(connection, question, top_k, self.reranker, rewriter)
                    )
                except (RuntimeError, MemoryError, ValueError):
                    logger.exception("Reranking failed; using the fused order")
                    chunks = self._retrieve(connection, question, top_k, None, None)
                    return Found(chunks, ["rerank"])
            return Found(self._retrieve(connection, question, top_k, None, rewriter))

    def _retrieve(
        self,
        connection: psycopg.Connection,
        question: str,
        top_k: int,
        reranker: Reranker | None,
        rewriter: Rewriter | None,
    ) -> list[RetrievedChunk]:
        return retrieve(
            connection, self.embedder, question, top_k, self.settings, reranker, rewriter
        )

    def search_only(self, found: Found) -> SearchOnlyReason | None:
        """Why this question gets no generated answer, if it doesn't. A question gate 1
        declines makes no LLM call, so it doesn't count towards the daily limit."""
        api = self.settings.api
        if not api.generation_enabled:
            return "generation_off"
        gate = self._for(found).abstention
        if gate.enabled and not confident(found.chunks, gate):
            return None
        return None if self.take_answer() else "daily_limit"

    def take_answer(self) -> bool:
        """Use one of today's answers; false when none are left."""
        with self.pool.connection() as connection:
            taken = take_answer(connection, self.settings.api.daily_request_limit)
        if not taken:
            logger.warning("Daily answer limit reached; serving passages only")
        return taken

    def answer(self, question: str, found: Found) -> Iterator[Sources | Token | Response]:
        """The streamed response."""
        return stream_response(
            self.client, self._for(found), question, found.chunks, self.count_tokens, self.root
        )

    def _for(self, found: Found) -> Settings:
        """The settings for these chunks. Gate 1 reads rerank scores, so it is off
        without them."""
        if "rerank" not in found.degraded:
            return self.settings
        gate = self.settings.abstention.model_copy(update={"enabled": False})
        return self.settings.model_copy(update={"abstention": gate})

    def sources(self, chunks: Sequence[RetrievedChunk]) -> list[SourceOut]:
        """The chunks as the API returns them, with their boxes and the document's URL."""
        ids = [part for chunk in chunks for part in chunk.chunk_id.split("+")]
        with self.pool.connection() as connection:
            rows = connection.execute(
                """
                SELECT c.id::text, c.bboxes, d.url
                FROM chunks c JOIN documents d ON d.id = c.document_id
                WHERE c.id = ANY(%s::uuid[])
                """,
                (ids,),
            ).fetchall()
        details: dict[str, tuple[Any, str | None]] = {row[0]: (row[1], row[2]) for row in rows}
        return [_source(position, chunk, details) for position, chunk in enumerate(chunks, start=1)]

    def record(self, question: str, done: DoneEvent) -> None:
        """Store the redacted question and answer. A failure is only logged: the person
        still gets the answer."""
        role = self.settings.llm.roles[self.settings.generation.role]
        try:
            with self.pool.connection() as connection:
                save_query(connection, question, done, role.model, config_hash(self.settings))
        except (psycopg.Error, PoolTimeout) as error:
            logger.error("Query not stored: %s", type(error).__name__)

    def feedback(self, feedback: FeedbackRequest) -> bool:
        """Store a rating; false when the answer isn't known."""
        with self.pool.connection() as connection:
            return save_feedback(connection, feedback)

    def page(self, document_id: str, page: int, base_url: str) -> PageOut | None:
        """A link to a page image; None when the document has no such page."""
        with self.pool.connection() as connection:
            pages = page_count(connection, document_id)
        if self.pages is None or pages is None or not 1 <= page <= pages:
            return None
        url = self.pages.link(document_id, page, base_url)
        if url is None:
            return None
        return PageOut(
            url=url, scale=self.settings.ingest.page_images.scale, page=page, page_count=pages
        )

    def ready(self) -> bool:
        """Whether the database answers."""
        try:
            with self.pool.connection(timeout=2) as connection:
                connection.execute("SELECT 1")
        except psycopg.Error:
            return False
        return True

    def close(self) -> None:
        self.pool.close()
        if self.pages is not None:
            self.pages.close()


def _source(
    position: int, chunk: RetrievedChunk, details: dict[str, tuple[Any, str | None]]
) -> SourceOut:
    parts = [details[part] for part in chunk.chunk_id.split("+") if part in details]
    return SourceOut(
        id=source_label(position),
        chunk_id=chunk.chunk_id,
        document_id=chunk.source_id,
        document=chunk.title,
        section=chunk.section_path,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        effective_date=chunk.effective_date,
        url=next((url for _, url in parts), None),
        text=chunk.content,
        boxes=[Box.model_validate(box) for boxes, _ in parts for box in boxes or []],
    )


def serving_settings(root: Path = Path()) -> Settings:
    """The default config with the serving pipeline merged over it (`api.pipeline`), and
    the LLM client set for live requests: no disk cache, because it would store users'
    questions, and short waits."""
    path = root / DEFAULT_CONFIG_PATH
    api = load_settings(path).api
    settings = load_settings(path, root / api.pipeline)
    llm = settings.llm.model_copy(
        update={
            "cache": settings.llm.cache.model_copy(update={"enabled": False}),
            "timeout_s": api.request_timeout_s,
            "max_retries": api.llm_max_retries,
        }
    )
    overrides: dict[str, Any] = {
        field: value
        for name, field in ENV_OVERRIDES.items()
        if (value := os.environ.get(name, "").strip())
    }
    if "allowed_origins" in overrides:
        origins = [origin.strip() for origin in overrides.pop("allowed_origins").split(",")]
        api = api.model_copy(update={"allowed_origins": origins})
    if kind := os.environ.get(PAGE_STORE_ENV, "").strip():
        overrides["pages"] = api.pages.model_dump() | {"kind": kind}
    api = ApiConfig.model_validate(api.model_dump() | overrides)
    return settings.model_copy(update={"llm": llm, "api": api})


def load_engine(settings: Settings, root: Path = Path()) -> Engine:
    """Load the models and open the pool. The model packages are imported here, so the
    API module itself loads without PyTorch (CI)."""
    if settings.agent.enabled:
        raise ValueError("the API serves the fixed pipeline: turn agent.enabled off")

    from verity_rag.ingest.embed import SentenceTransformerEmbedder
    from verity_rag.llm import LLMClient
    from verity_rag.retrieval.rerank import CrossEncoderReranker

    embedder = SentenceTransformerEmbedder(settings.embedding)
    client = LLMClient(settings.llm)
    return Engine(
        settings=settings,
        pool=connection_pool(max_size=settings.api.pool_size),
        embedder=embedder,
        client=client,
        count_tokens=lambda text: len(embedder.encode(text)),
        reranker=CrossEncoderReranker(settings.rerank) if settings.rerank.enabled else None,
        rewriter=Rewriter(client, settings.rewrite, root) if settings.rewrite.enabled else None,
        pages=page_store(
            settings.api.pages,
            root / settings.ingest.data_dir / "pages",
            settings.ingest.page_images.format,
        ),
        root=root,
    )
