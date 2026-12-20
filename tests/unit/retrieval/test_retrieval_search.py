from typing import Any

import pytest

from verity_rag.config import RetrievalConfig
from verity_rag.retrieval import search as search_module
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.search import reciprocal_rank_fusion, search


def chunk(chunk_id: str, distance: float | None = None) -> RetrievedChunk:
    return RetrievedChunk(chunk_id, "act", "Act", None, 1, 1, chunk_id, distance)


def ids(chunks: list[RetrievedChunk]) -> list[str]:
    return [found.chunk_id for found in chunks]


def test_rrf_ranks_chunks_found_by_both_lists_first() -> None:
    dense = [chunk("a", 0.1), chunk("b", 0.2), chunk("c", 0.3)]
    keyword = [chunk("c"), chunk("d"), chunk("a")]

    fused = reciprocal_rank_fusion([dense, keyword], k=60)

    # a: 1/61 + 1/63; c: 1/63 + 1/61 (tie, a seen first); b: 1/62; d: 1/62 (b seen first)
    assert ids(fused) == ["a", "c", "b", "d"]
    assert [found.distance for found in fused] == [0.1, 0.3, 0.2, None]


def test_a_small_k_rewards_the_top_ranks_more() -> None:
    dense = [chunk("a"), chunk("p"), chunk("q"), chunk("b")]
    keyword = [chunk("r"), chunk("s"), chunk("t"), chunk("b")]

    assert ids(reciprocal_rank_fusion([dense, keyword], k=60))[0] == "b"  # 2/64 > 1/61
    assert ids(reciprocal_rank_fusion([dense, keyword], k=1))[0] == "a"  # 1/2 > 2/5
    assert reciprocal_rank_fusion([], k=60) == []


def fake_lists(monkeypatch: pytest.MonkeyPatch, calls: list[tuple[str, int]]) -> None:
    def dense(
        _connection: Any, _embedder: Any, _q: str, top_k: int, _v: str
    ) -> list[RetrievedChunk]:
        calls.append(("dense", top_k))
        return [chunk("a", 0.1), chunk("b", 0.2), chunk("c", 0.3)][:top_k]

    def keyword(_connection: Any, _q: str, top_k: int, _v: str) -> list[RetrievedChunk]:
        calls.append(("keyword", top_k))
        return [chunk("c"), chunk("e")][:top_k]

    monkeypatch.setattr(search_module, "dense_search", dense)
    monkeypatch.setattr(search_module, "keyword_search", keyword)


def test_dense_mode_runs_dense_search_only(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, int]] = []
    fake_lists(monkeypatch, calls)
    config = RetrievalConfig(mode="dense", dense_top_k=2)

    assert ids(search(None, None, "q", 2, config, "v")) == ["a", "b"]  # type: ignore[arg-type]
    assert calls == [("dense", 2)]


def test_hybrid_mode_fuses_both_lists_to_the_candidate_depth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, int]] = []
    fake_lists(monkeypatch, calls)
    config = RetrievalConfig(mode="hybrid", dense_top_k=2, candidates=3, rrf_k=60)

    found = search(None, None, "q", 2, config, "v")  # type: ignore[arg-type]

    assert ids(found) == ["c", "a"]  # c is in both lists
    assert calls == [("dense", 3), ("keyword", 3)]
