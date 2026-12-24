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
from psycopg_pool import ConnectionPool

from verity_rag.api.schemas import Box, SourceOut
from verity_rag.config import DEFAULT_CONFIG_PATH, Settings, load_settings
from verity_rag.db.session import connection_pool
from verity_rag.generation.generator import StreamingClient, source_label
from verity_rag.generation.pipeline import Response, Sources, Token, stream_response
from verity_rag.ingest.embed import Embedder
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.rerank import Reranker
from verity_rag.retrieval.rewrite import Rewriter
from verity_rag.retrieval.search import retrieve

logger = logging.getLogger(__name__)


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

    def answer(self, question: str, found: Found) -> Iterator[Sources | Token | Response]:
        """The streamed response. Gate 1 reads rerank scores, so it is off without them."""
        settings = self.settings
        if "rerank" in found.degraded:
            gate = settings.abstention.model_copy(update={"enabled": False})
            settings = settings.model_copy(update={"abstention": gate})
        return stream_response(
            self.client, settings, question, found.chunks, self.count_tokens, self.root
        )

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
    switch = os.environ.get("GENERATION_ENABLED", "").strip().lower()
    if switch:
        api = api.model_copy(update={"generation_enabled": switch in {"1", "true", "yes", "on"}})
    return settings.model_copy(update={"llm": llm, "api": api})


def load_engine(settings: Settings, root: Path = Path()) -> Engine:
    """Load the models and open the pool. The model packages are imported here, so the
    API module itself loads without PyTorch (CI)."""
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
        root=root,
    )
