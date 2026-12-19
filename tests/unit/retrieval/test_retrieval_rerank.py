from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from verity_rag.config import DEFAULT_CONFIG_PATH, Settings, load_settings, merge
from verity_rag.retrieval import search as search_module
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.rerank import passage_text, rerank
from verity_rag.retrieval.search import retrieve

REPO_ROOT = Path(__file__).resolve().parents[3]


def chunk(chunk_id: str, header: str | None = None) -> RetrievedChunk:
    return RetrievedChunk(chunk_id, "act", "Act", None, 1, 1, f"text {chunk_id}", 0.1, header)


class LengthReranker:
    """Scores a text by its length, and records what it was asked."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        self.calls.append((question, list(texts)))
        return [float(len(text)) for text in texts]


def test_rerank_orders_the_top_depth_by_score_and_keeps_the_rest() -> None:
    chunks = [chunk("a"), chunk("bbb"), chunk("cc"), chunk("dddd")]
    reranker = LengthReranker()

    reranked = rerank(reranker, "q", chunks, depth=3)

    assert [found.chunk_id for found in reranked] == ["bbb", "cc", "a", "dddd"]
    assert [found.rerank_score for found in reranked] == [8.0, 7.0, 6.0, None]
    assert reranker.calls == [("q", ["text a", "text bbb", "text cc"])]


def test_ties_keep_their_order_and_an_empty_list_scores_nothing() -> None:
    reranker = LengthReranker()

    tied = rerank(reranker, "q", [chunk("x"), chunk("y")], 5)

    assert [found.chunk_id for found in tied] == ["x", "y"]
    assert rerank(reranker, "q", [], 5) == []
    assert len(reranker.calls) == 1


def test_the_reranker_sees_the_header_the_chunk_was_embedded_with() -> None:
    assert passage_text(chunk("a", "Wages Act > Section 5")) == "Wages Act > Section 5\ntext a"
    assert passage_text(chunk("a")) == "text a"


def settings_with(rerank_depth: int) -> Settings:
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)
    data = merge(settings.model_dump(mode="json"), {"rerank": {"depth": rerank_depth}})
    return Settings.model_validate(data)


def test_retrieve_searches_deep_enough_to_rerank_then_cuts_to_top_k(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    depths: list[int] = []

    def fake_search(*args: Any) -> list[RetrievedChunk]:
        depths.append(args[3])
        return [chunk("a"), chunk("bbb"), chunk("cc"), chunk("dddd")][: args[3]]

    monkeypatch.setattr(search_module, "search", fake_search)
    settings = settings_with(rerank_depth=3)

    plain = retrieve(None, None, "q", 2, settings)  # type: ignore[arg-type]
    reranked = retrieve(None, None, "q", 2, settings, LengthReranker())  # type: ignore[arg-type]

    assert [found.chunk_id for found in plain] == ["a", "bbb"]
    assert [found.chunk_id for found in reranked] == ["bbb", "cc"]
    assert depths == [2, 3]
