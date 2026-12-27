"""Local embeddings with the configured model (bge-m3) on CPU (ADR-004, docs/design.md §8.4).

The same model embeds chunks at ingestion and questions at query time, and its
tokenizer counts chunk sizes. `sentence-transformers` is in the `ingest` dependency
group, so it is imported only when a model is loaded.
"""

import logging
from collections.abc import Sequence
from typing import Any, Protocol

from verity_rag.config import EmbeddingConfig

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    """Turns texts into unit-length vectors of `dimensions` floats."""

    @property
    def model_name(self) -> str: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class EmbeddingError(RuntimeError):
    """The model returned vectors of the wrong size."""


class SentenceTransformerEmbedder:
    """`bge-m3` (or another configured model) through `sentence-transformers`."""

    def __init__(self, config: EmbeddingConfig) -> None:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model %s on %s", config.model, config.device)
        self._config = config
        self._model: Any = SentenceTransformer(
            config.model, revision=config.revision, device=config.device
        )

    @property
    def model_name(self) -> str:
        return self._config.model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self._model.encode(
            list(texts),
            batch_size=self._config.batch_size,
            normalize_embeddings=True,  # cosine distance on unit vectors
            convert_to_numpy=True,
        )
        result: list[list[float]] = vectors.tolist()
        check_dimensions(result, self._config.dimensions)
        return result

    def encode(self, text: str) -> list[int]:
        """Token IDs without special tokens: the chunker's `Tokenizer`."""
        ids: list[int] = self._model.tokenizer.encode(text, add_special_tokens=False)
        return ids

    def decode(self, token_ids: Sequence[int]) -> str:
        text: str = self._model.tokenizer.decode(list(token_ids))
        return text


def check_dimensions(vectors: Sequence[Sequence[float]], dimensions: int) -> None:
    """Fail early if the model doesn't match the `vector(n)` column."""
    for vector in vectors:
        if len(vector) != dimensions:
            raise EmbeddingError(f"Expected {dimensions} dimensions, got {len(vector)}")
