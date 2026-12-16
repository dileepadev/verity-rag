from collections.abc import Sequence
from typing import Any

import pytest

from verity_rag.config import ChunkingConfig
from verity_rag.ingest.chunk import fixed_chunks


class CharTokenizer:
    """One token per character: sizes are easy to reason about."""

    def encode(self, text: str) -> list[int]:
        return [ord(char) for char in text]

    def decode(self, token_ids: Sequence[int]) -> str:
        return "".join(chr(token) for token in token_ids)


def item(text: str, page: int, path: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "text",
        "text": text,
        "section_path": path or [],
        "provenance": [{"page_no": page, "bbox": [1.0, 2.0, 3.0, 4.0]}],
    }


def config(size: int, overlap: int = 0) -> ChunkingConfig:
    return ChunkingConfig(max_tokens=size, overlap_tokens=overlap, chunker_version="test-v1")


def test_cuts_fixed_windows_and_keeps_pages() -> None:
    items = [item("aaaa", 1, ["Act", "Part I"]), item("bbbb", 2), item("cccc", 3)]

    chunks = fixed_chunks(items, CharTokenizer(), config(10))

    assert [chunk.content for chunk in chunks] == ["aaaa\nbbbb", "cccc"]
    assert [chunk.token_count for chunk in chunks] == [10, 4]
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 2)
    assert chunks[0].section_path == "Act > Part I"
    assert chunks[1].section_path is None
    assert chunks[0].bboxes[1] == {"page": 2, "x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}
    assert [chunk.index for chunk in chunks] == [0, 1]
    assert {chunk.content_type for chunk in chunks} == {"text"}


def test_a_long_item_spans_several_chunks_with_its_page() -> None:
    chunks = fixed_chunks([item("x" * 25, 7)], CharTokenizer(), config(10))

    assert [chunk.token_count for chunk in chunks] == [10, 10, 5]
    assert {(chunk.page_start, chunk.page_end) for chunk in chunks} == {(7, 7)}


def test_overlap_repeats_the_tail_of_the_previous_chunk() -> None:
    chunks = fixed_chunks([item("abcdefghij", 1)], CharTokenizer(), config(6, overlap=2))

    assert [chunk.content for chunk in chunks] == ["abcdef", "efghij"]


def test_empty_items_and_empty_documents_give_no_chunks() -> None:
    assert fixed_chunks([item("  ", 1)], CharTokenizer(), config(10)) == []
    assert fixed_chunks([], CharTokenizer(), config(10)) == []


def test_content_hash_follows_the_text() -> None:
    first, second = (fixed_chunks([item(text, 1)], CharTokenizer(), config(50))[0] for text in "ab")

    assert len(first.content_sha256) == 64
    assert first.content_sha256 != second.content_sha256


def test_overlap_must_be_smaller_than_the_chunk() -> None:
    with pytest.raises(ValueError, match="overlap_tokens"):
        config(10, overlap=10)
