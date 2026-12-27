"""Reranking with a local cross-encoder on CPU (ADR-004, ADR-012, docs/design.md
§8.5 step 5, experiment E4).

The cross-encoder reads the question and each chunk together, so it ranks better
than the vectors and the keyword scores it reorders, and costs more: only the top
`rerank.depth` chunks are scored, and the rest keep their order after them. A
chunk is scored with the header line it was embedded with (E2). Each model
scores on its own scale (`bge-reranker-v2-m3`: 0 to 1), so the abstention gate's
thresholds (§8.7) hold for one model only.
`sentence-transformers` is in the `embed` dependency group, so it is imported only
when the model is loaded.
"""

import dataclasses
import logging
from collections.abc import Sequence
from typing import Any, Protocol

from verity_rag.config import RerankConfig
from verity_rag.retrieval.dense import RetrievedChunk

logger = logging.getLogger(__name__)


class Reranker(Protocol):
    """Scores how well each text answers the question; higher is better."""

    def score(self, question: str, texts: Sequence[str]) -> list[float]: ...


class CrossEncoderReranker:
    """The configured cross-encoder through `sentence-transformers`."""

    def __init__(self, config: RerankConfig) -> None:
        from sentence_transformers import CrossEncoder

        logger.info("Loading rerank model %s on %s", config.model, config.device)
        self._config = config
        self._model: Any = CrossEncoder(
            config.model,
            revision=config.revision,
            device=config.device,
            max_length=config.max_length,
        )

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        scores = self._model.predict(
            [(question, text) for text in texts],
            batch_size=self._config.batch_size,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        result: list[float] = [float(value) for value in scores]
        return result


def rerank(
    reranker: Reranker, question: str, chunks: Sequence[RetrievedChunk], depth: int
) -> list[RetrievedChunk]:
    """The top `depth` chunks by rerank score (ties keep their order), each with its
    `rerank_score`, then the rest in their order."""
    head, tail = list(chunks[:depth]), list(chunks[depth:])
    if not head:
        return tail
    scores = reranker.score(question, [passage_text(chunk) for chunk in head])
    order = sorted(range(len(head)), key=lambda index: -scores[index])
    scored = [dataclasses.replace(head[index], rerank_score=scores[index]) for index in order]
    return scored + tail


def passage_text(chunk: RetrievedChunk) -> str:
    """The text the chunk was embedded as: its header line (E2), if any, then its content."""
    return f"{chunk.context_header}\n{chunk.content}" if chunk.context_header else chunk.content
