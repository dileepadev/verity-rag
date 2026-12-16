"""Write documents and their chunks to Postgres; skip what is already indexed (design §8.4, §9).

A document is re-indexed only when its file (SHA-256), `chunker_version` or
`embedding_model` changed; its old chunks are replaced in the same transaction.
"""

import json
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

import psycopg
from pgvector import Vector

from verity_rag.config import ChunkingConfig
from verity_rag.ingest.chunk import Chunk, Tokenizer, fixed_chunks
from verity_rag.ingest.embed import Embedder
from verity_rag.ingest.fetch import Source

logger = logging.getLogger(__name__)

IndexStatus = Literal["indexed", "skipped"]

# Stable IDs: the same source and file always get the same document ID.
_NAMESPACE = uuid.UUID("5f0c3a52-7c51-4f1e-9a8b-3d0e6c2b9a41")


@dataclass(frozen=True, slots=True)
class IndexResult:
    """One document's indexing outcome."""

    status: IndexStatus
    chunks: int


def document_id(source_id: str) -> uuid.UUID:
    """The document row's ID; stable across re-indexing so `superseded_by` links survive."""
    return uuid.uuid5(_NAMESPACE, source_id)


def index_document(
    connection: psycopg.Connection,
    source: Source,
    normalized: dict[str, Any],
    *,
    tokenizer: Tokenizer,
    embedder: Embedder,
    chunking: ChunkingConfig,
) -> IndexResult:
    """Chunk, embed and store one parsed document, unless it is already up to date."""
    stored = _stored_state(connection, source.id)
    current = (normalized["sha256"], chunking.chunker_version, embedder.model_name)
    if stored is not None and stored[0] == current:
        return IndexResult("skipped", stored[1])
    chunks = fixed_chunks(normalized["items"], tokenizer, chunking)
    logger.info("Embedding %d chunks of %s", len(chunks), source.id)
    vectors = embedder.embed([chunk.content for chunk in chunks]) if chunks else []
    with connection.transaction():
        doc_id = _upsert_document(connection, source, normalized)
        connection.execute("DELETE FROM chunks WHERE document_id = %s", (doc_id,))
        _insert_chunks(connection, doc_id, chunks, vectors, chunking, embedder.model_name)
    return IndexResult("indexed", len(chunks))


EmbedderFactory = Callable[[], "IndexModel"]


class IndexModel(Embedder, Tokenizer, Protocol):
    """One model that both embeds and counts tokens (bge-m3)."""


def index_corpus(
    connection: psycopg.Connection,
    sources: Sequence[Source],
    parsed_dir: Path,
    *,
    model_factory: EmbedderFactory,
    model_name: str,
    chunking: ChunkingConfig,
) -> dict[str, IndexResult | Exception]:
    """Index every source that has parsed output; one failure doesn't stop the rest.

    The model is loaded only if some document needs (re-)indexing.
    """
    model: IndexModel | None = None
    results: dict[str, IndexResult | Exception] = {}
    for source in sources:
        path = parsed_dir / source.id / "normalized.json"
        if not path.is_file():
            continue
        normalized = json.loads(path.read_text(encoding="utf-8"))
        try:
            wanted = (normalized["sha256"], chunking.chunker_version, model_name)
            stored = _stored_state(connection, source.id)
            if stored is not None and stored[0] == wanted:
                results[source.id] = IndexResult("skipped", stored[1])
                continue
            if model is None:
                model = model_factory()
            results[source.id] = index_document(
                connection, source, normalized, tokenizer=model, embedder=model, chunking=chunking
            )
        except Exception as error:  # one bad document must not stop the corpus
            logger.exception("Indexing failed for %s", source.id)
            results[source.id] = error
    link_superseded(connection, sources)
    return results


def link_superseded(connection: psycopg.Connection, sources: Sequence[Source]) -> None:
    """Set `superseded_by` on every document a newer source replaces (design §8.5 step 6)."""
    with connection.transaction():
        connection.execute("UPDATE documents SET superseded_by = NULL")
        for source in sources:
            if source.supersedes is not None:
                connection.execute(
                    "UPDATE documents SET superseded_by = %s WHERE id = %s",
                    (document_id(source.id), document_id(source.supersedes)),
                )


def _stored_state(
    connection: psycopg.Connection, source_id: str
) -> tuple[tuple[str, str, str], int] | None:
    """((sha256, chunker_version, embedding_model), chunk count) if the document is stored
    and all its chunks agree; None otherwise."""
    row = connection.execute(
        """
        SELECT d.sha256,
               min(c.chunker_version), max(c.chunker_version),
               min(c.embedding_model), max(c.embedding_model),
               count(c.id)
        FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
        WHERE d.source_id = %s
        GROUP BY d.sha256
        """,
        (source_id,),
    ).fetchone()
    if row is None:
        return None
    sha256, chunker_min, chunker_max, model_min, model_max, count = row
    if count == 0 or chunker_min != chunker_max or model_min != model_max:
        return None
    return (sha256, chunker_min, model_min), count


def _upsert_document(
    connection: psycopg.Connection, source: Source, normalized: dict[str, Any]
) -> uuid.UUID:
    doc_id = document_id(source.id)
    connection.execute(
        """
        INSERT INTO documents (id, source_id, title, publisher, language, version_label,
                               effective_date, url, sha256, page_count, license)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id) DO UPDATE SET
          title = EXCLUDED.title, publisher = EXCLUDED.publisher,
          language = EXCLUDED.language, version_label = EXCLUDED.version_label,
          effective_date = EXCLUDED.effective_date, url = EXCLUDED.url,
          sha256 = EXCLUDED.sha256, page_count = EXCLUDED.page_count,
          license = EXCLUDED.license, ingested_at = now()
        """,
        (
            doc_id,
            source.id,
            source.title,
            source.publisher,
            source.language,
            source.version_label,
            source.effective_date,
            source.url,
            normalized["sha256"],
            normalized["page_count"],
            source.license,
        ),
    )
    return doc_id


def _insert_chunks(
    connection: psycopg.Connection,
    doc_id: uuid.UUID,
    chunks: Sequence[Chunk],
    vectors: Sequence[Sequence[float]],
    chunking: ChunkingConfig,
    model_name: str,
) -> None:
    rows = [
        (
            uuid.uuid5(doc_id, f"{chunking.chunker_version}:{chunk.index}"),
            doc_id,
            chunk.section_path,
            chunk.page_start,
            chunk.page_end,
            json.dumps(chunk.bboxes),
            chunk.content_type,
            chunk.content,
            chunk.token_count,
            Vector(list(vector)),
            chunk.content_sha256,
            model_name,
            chunking.chunker_version,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    with connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO chunks (id, document_id, section_path, page_start, page_end, bboxes,
                                content_type, content, token_count, embedding,
                                content_sha256, embedding_model, chunker_version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            rows,
        )
