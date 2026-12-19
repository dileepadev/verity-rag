"""Dense retrieval: the chunks nearest to the question by cosine distance (design §8.5 step 2).

Superseded documents are left out (step 6). Rows must come from the configured
embedding model and index version, so one index can hold several chunking configs
without mixing them. When Postgres uses the HNSW index, a strict iterative scan
keeps going until `top_k` rows pass those filters (pgvector 0.8).
"""

from dataclasses import dataclass
from datetime import date

import psycopg
from pgvector import Vector

from verity_rag.ingest.embed import Embedder


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """A chunk and the document it came from, in rank order."""

    chunk_id: str
    source_id: str
    title: str
    section_path: str | None
    page_start: int
    page_end: int
    content: str
    distance: float | None  # cosine distance, 0 is identical; None: found by keyword only
    context_header: str | None = None  # the header line embedded with it (E2)
    effective_date: date | None = None  # the document's
    rerank_score: float | None = None  # 0 to 1, set by the reranker (E4)


HNSW_EF_SEARCH_MIN = 40  # pgvector's default


def dense_search(
    connection: psycopg.Connection,
    embedder: Embedder,
    question: str,
    top_k: int,
    index_version: str,
) -> list[RetrievedChunk]:
    """The `top_k` nearest chunks of `index_version` from current (not superseded) documents."""
    query_vector = Vector(embedder.embed([question])[0])
    with connection.transaction():
        connection.execute(
            "SELECT set_config('hnsw.ef_search', %s, true), "
            "set_config('hnsw.iterative_scan', 'strict_order', true)",
            (str(max(top_k, HNSW_EF_SEARCH_MIN)),),
        )
        rows = connection.execute(
            """
            SELECT c.id::text, d.source_id, d.title, c.section_path, c.page_start, c.page_end,
                   c.content, c.embedding <=> %(query)s AS distance, c.context_header,
                   d.effective_date
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE d.superseded_by IS NULL
              AND c.embedding_model = %(model)s AND c.chunker_version = %(version)s
            ORDER BY c.embedding <=> %(query)s
            LIMIT %(top_k)s
            """,
            {
                "query": query_vector,
                "model": embedder.model_name,
                "version": index_version,
                "top_k": top_k,
            },
        ).fetchall()
    return [RetrievedChunk(*row) for row in rows]
