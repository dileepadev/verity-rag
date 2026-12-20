"""Write documents and their chunks to Postgres; skip what is already indexed (design §8.4, §9).

One index holds the chunks of several chunking configs side by side, one per
`index_version` (the chunker version, plus `+ctx` with contextual headers), so
experiments and the CI gate can each read their own. A document is re-indexed for a
version when its file (SHA-256), that version's chunks or the embedding model
changed. A new file replaces the chunks of every version, since they all describe
the old file; otherwise only the version being indexed is replaced.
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
from verity_rag.ingest.chunk import Chunk, Tokenizer, chunk_document, contextual_header
from verity_rag.ingest.embed import Embedder
from verity_rag.ingest.fetch import Source
from verity_rag.ingest.layout import clean_layout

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
    version = chunking.index_version
    stored = _stored_state(connection, source.id, version, embedder.model_name)
    if stored is not None and stored[0] == normalized["sha256"]:
        return IndexResult("skipped", stored[1])
    chunks = chunk_document(_items(normalized, chunking), tokenizer, chunking)
    headers = [
        contextual_header(source.title, source.effective_date, chunk.section_path)
        if chunking.contextual_headers
        else None
        for chunk in chunks
    ]
    logger.info("Embedding %d chunks of %s (%s)", len(chunks), source.id, version)
    texts = [
        f"{header}\n{chunk.content}" if header else chunk.content
        for chunk, header in zip(chunks, headers, strict=True)
    ]
    vectors = embedder.embed(texts) if chunks else []
    with connection.transaction():
        doc_id = document_id(source.id)
        old = connection.execute("SELECT sha256 FROM documents WHERE id = %s", (doc_id,)).fetchone()
        _upsert_document(connection, source, normalized)
        if old is not None and old[0] != normalized["sha256"]:
            connection.execute("DELETE FROM chunks WHERE document_id = %s", (doc_id,))
        else:
            connection.execute(
                "DELETE FROM chunks WHERE document_id = %s AND chunker_version = %s",
                (doc_id, version),
            )
        _insert_chunks(connection, doc_id, chunks, headers, vectors, version, embedder.model_name)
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
            stored = _stored_state(connection, source.id, chunking.index_version, model_name)
            if stored is not None and stored[0] == normalized["sha256"]:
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


def _items(normalized: dict[str, Any], chunking: ChunkingConfig) -> list[dict[str, Any]]:
    """The parsed items, after the layout cleanup when it is switched on (#69)."""
    items: list[dict[str, Any]] = normalized["items"]
    if not chunking.layout_cleanup:
        return items
    widths = {page["page_no"]: page["width"] for page in normalized["pages"]}
    return clean_layout(items, widths)


def _stored_state(
    connection: psycopg.Connection, source_id: str, version: str, model: str
) -> tuple[str, int] | None:
    """(sha256, chunk count) if the document has chunks of this version from this
    embedding model, and none of the version from another model; None otherwise."""
    row = connection.execute(
        """
        SELECT d.sha256,
               count(c.id) FILTER (WHERE c.embedding_model = %(model)s),
               count(c.id) FILTER (WHERE c.embedding_model <> %(model)s)
        FROM documents d
        LEFT JOIN chunks c ON c.document_id = d.id AND c.chunker_version = %(version)s
        WHERE d.source_id = %(source)s
        GROUP BY d.sha256
        """,
        {"source": source_id, "version": version, "model": model},
    ).fetchone()
    if row is None:
        return None
    sha256, count, other_model = row
    if count == 0 or other_model:
        return None
    return sha256, count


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
    headers: Sequence[str | None],
    vectors: Sequence[Sequence[float]],
    version: str,
    model_name: str,
) -> None:
    rows = [
        (
            uuid.uuid5(doc_id, f"{version}:{chunk.index}"),
            doc_id,
            chunk.section_path,
            chunk.page_start,
            chunk.page_end,
            json.dumps(chunk.bboxes),
            chunk.content_type,
            chunk.content,
            header,
            chunk.token_count,
            Vector(list(vector)),
            chunk.content_sha256,
            model_name,
            version,
        )
        for chunk, header, vector in zip(chunks, headers, vectors, strict=True)
    ]
    with connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO chunks (id, document_id, section_path, page_start, page_end, bboxes,
                                content_type, content, context_header, token_count,
                                embedding, content_sha256, embedding_model, chunker_version)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            rows,
        )
