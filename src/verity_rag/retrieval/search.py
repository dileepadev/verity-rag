"""Retrieval with the configured mode (design §8.5): dense only (E0-E2), or hybrid
(E3): the dense and keyword lists, each `candidates` deep, merged by Reciprocal
Rank Fusion (Appendix E), which needs no score normalisation. With a reranker
(E4), the top `rerank.depth` are then reordered by the cross-encoder."""

from collections.abc import Sequence

import psycopg

from verity_rag.config import RetrievalConfig, Settings
from verity_rag.ingest.embed import Embedder
from verity_rag.retrieval.dense import RetrievedChunk, dense_search
from verity_rag.retrieval.keyword import keyword_search
from verity_rag.retrieval.rerank import Reranker, rerank
from verity_rag.retrieval.rewrite import Rewriter


def retrieve(
    connection: psycopg.Connection,
    embedder: Embedder,
    question: str,
    top_k: int,
    settings: Settings,
    reranker: Reranker | None = None,
    rewriter: Rewriter | None = None,
) -> list[RetrievedChunk]:
    """The `top_k` chunks for the question: searched (for each rewritten query too,
    fused by RRF, when a rewriter is given), then reranked against the question if a
    reranker is given (at least `rerank.depth` are searched for it to choose from)."""
    depth = max(top_k, settings.rerank.depth) if reranker else top_k
    queries = rewriter.queries(question) if rewriter else [question]
    version = settings.chunking.index_version
    lists = [
        search(connection, embedder, query, depth, settings.retrieval, version) for query in queries
    ]
    chunks = (
        lists[0] if len(lists) == 1 else reciprocal_rank_fusion(lists, settings.retrieval.rrf_k)
    )
    if reranker is not None:
        chunks = rerank(reranker, question, chunks, settings.rerank.depth)
    return chunks[:top_k]


def search(
    connection: psycopg.Connection,
    embedder: Embedder,
    question: str,
    top_k: int,
    retrieval: RetrievalConfig,
    index_version: str,
) -> list[RetrievedChunk]:
    """The `top_k` chunks for the question, best first."""
    if retrieval.mode == "dense":
        return dense_search(connection, embedder, question, top_k, index_version)
    depth = max(top_k, retrieval.candidates)
    dense = dense_search(connection, embedder, question, depth, index_version)
    keyword = keyword_search(connection, question, depth, index_version)
    return reciprocal_rank_fusion([dense, keyword], retrieval.rrf_k)[:top_k]


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[RetrievedChunk]], k: int
) -> list[RetrievedChunk]:
    """Every chunk once, by the sum of 1 / (k + rank) over the lists it is in. A tie
    keeps the order of first appearance, and a chunk keeps its first list's fields
    (the dense distance, when dense is first)."""
    scores: dict[str, float] = {}
    chunks: dict[str, RetrievedChunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank)
            chunks.setdefault(chunk.chunk_id, chunk)
    order = sorted(chunks, key=lambda chunk_id: -scores[chunk_id])
    return [chunks[chunk_id] for chunk_id in order]
