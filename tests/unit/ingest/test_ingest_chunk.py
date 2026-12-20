from collections.abc import Sequence
from datetime import date
from typing import Any

import pytest

from verity_rag.config import ChunkingConfig
from verity_rag.ingest.chunk import (
    chunk_document,
    contextual_header,
    fixed_chunks,
    item_text,
    margin_title,
    structure_chunks,
)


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


def structure(
    max_tokens: int,
    min_tokens: int = 0,
    overlap: int = 0,
    headers: bool = False,
    cleanup: bool = False,
) -> ChunkingConfig:
    return ChunkingConfig(
        strategy="structure",
        max_tokens=max_tokens,
        min_tokens=min_tokens,
        overlap_tokens=overlap,
        contextual_headers=headers,
        layout_cleanup=cleanup,
        chunker_version="s-v1",
    )


def typed(kind: str, text: str, page: int = 1, path: list[str] | None = None) -> dict[str, Any]:
    return item(text, page, path) | {"type": kind}


def test_each_numbered_section_becomes_its_own_chunk() -> None:
    items = [
        typed("section_header", "PART I", path=["PART I"]),
        item("1. Short title.", 1, ["PART I"]),
        item("2. Leave is ten days.", 1, ["PART I"]),
        item("(a) for shops;", 2, ["PART I"]),
    ]

    chunks = structure_chunks(items, CharTokenizer(), structure(100))

    assert [chunk.content for chunk in chunks] == [
        "PART I",
        "1. Short title.",
        "2. Leave is ten days.\n(a) for shops;",
    ]
    assert [chunk.section_path for chunk in chunks] == [
        "PART I",
        "PART I > Section 1",
        "PART I > Section 2",
    ]
    assert (chunks[2].page_start, chunks[2].page_end) == (1, 2)


def test_small_sections_merge_below_min_tokens_but_never_across_parts() -> None:
    items = [
        typed("section_header", "PART I", path=["PART I"]),
        item("1. One.", 1, ["PART I"]),
        item("2. Two two two.", 1, ["PART I"]),
        item("3. Three three three three.", 1, ["PART I"]),
        typed("section_header", "PART II", path=["PART II"]),
        item("4. Four.", 2, ["PART II"]),
    ]

    chunks = structure_chunks(items, CharTokenizer(), structure(60, min_tokens=20))

    assert [chunk.content for chunk in chunks] == [
        "PART I\n1. One.\n2. Two two two.",  # 14 tokens, then 30 >= 20: stop merging
        "3. Three three three three.",
        "PART II\n4. Four.",
    ]
    assert chunks[0].section_path == "PART I > Sections 1-2"


def test_a_long_section_splits_between_items_with_overlap() -> None:
    items = [item("5. " + "a" * 7, 1), item("b" * 10, 1), item("c" * 10, 2), item("d" * 10, 2)]

    chunks = structure_chunks(items, CharTokenizer(), structure(21, overlap=10))

    assert [chunk.content for chunk in chunks] == [
        "5. aaaaaaa\nbbbbbbbbbb",
        "bbbbbbbbbb\ncccccccccc",
        "cccccccccc\ndddddddddd",
    ]
    assert all(chunk.section_path == "Section 5" for chunk in chunks)
    assert all(chunk.token_count <= 21 for chunk in chunks)


def test_a_long_item_splits_between_sentences() -> None:
    items = [item("6. First rule. Second rule. Third rule.", 1)]

    chunks = structure_chunks(items, CharTokenizer(), structure(28))

    assert [chunk.content for chunk in chunks] == ["6. First rule. Second rule.", "Third rule."]


def test_one_sentence_longer_than_the_limit_is_cut_by_tokens() -> None:
    chunks = structure_chunks([item("x" * 25, 1)], CharTokenizer(), structure(10))

    assert [chunk.content for chunk in chunks] == ["x" * 10, "x" * 10, "x" * 5]


def test_a_table_is_its_own_chunk_and_the_section_goes_on_after_it() -> None:
    table = "| Age | Rate |\n| --- | --- |\n| 55 | 8% |"
    items = [
        item("7. Rates are:", 1),
        typed("table", table),
        item("as shown.", 1),
    ]

    chunks = structure_chunks(items, CharTokenizer(), structure(100))

    assert [(chunk.content, chunk.content_type) for chunk in chunks] == [
        ("7. Rates are:", "text"),
        (table, "table"),
        ("as shown.", "text"),
    ]
    assert [chunk.section_path for chunk in chunks] == ["Section 7"] * 3


def test_a_long_table_splits_by_rows_and_repeats_the_header() -> None:
    header = "| A | B |\n| - | - |"
    rows = [f"| {n} | {n} |" for n in range(1, 5)]
    table = "\n".join([header, *rows])

    chunks = structure_chunks([typed("table", table)], CharTokenizer(), structure(40))

    assert [chunk.content for chunk in chunks] == [
        "\n".join([header, *rows[:2]]),
        "\n".join([header, *rows[2:]]),
    ]
    assert all(chunk.content_type == "table" for chunk in chunks)


def test_chunk_document_follows_the_strategy() -> None:
    items = [item("1. One.", 1), item("2. Two.", 1)]

    assert len(chunk_document(items, CharTokenizer(), structure(100))) == 2
    assert len(chunk_document(items, CharTokenizer(), config(100))) == 1


def test_the_contextual_header_names_the_document_and_the_section() -> None:
    assert (
        contextual_header("Factories Ordinance", date(2021, 3, 1), "PART II > Section 12")
        == "Factories Ordinance (in force from 2021-03-01) > PART II > Section 12"
    )
    assert contextual_header("Wages Act", None, None) == "Wages Act"


def test_headers_get_their_own_index_version() -> None:
    assert structure(10).index_version == "s-v1"
    assert structure(10, headers=True).index_version == "s-v1+ctx"
    assert structure(10, headers=True, cleanup=True).index_version == "s-v1+clean+ctx"


def test_min_tokens_must_not_exceed_max_tokens() -> None:
    with pytest.raises(ValueError, match="min_tokens"):
        structure(10, min_tokens=11)


def noted(text: str, *notes: str) -> dict[str, Any]:
    return item(text, 1, ["PART I"]) | {"margin_notes": list(notes)}


def test_margin_notes_go_before_the_text_and_title_the_section() -> None:
    items = [
        noted("1. This Act may be cited as the Wages Act.", "Short title."),
        noted("2. Leave is ten days.", "[§ 2, 8 of 1971.]", "Annual leave."),
        noted("3. Wages are paid monthly.", "[§ 3, 8 of 1971.]"),
    ]

    chunks = structure_chunks(items, CharTokenizer(), structure(100))

    assert chunks[0].content == "Short title.\n1. This Act may be cited as the Wages Act."
    assert [chunk.section_path for chunk in chunks] == [
        "PART I > Section 1: Short title",
        "PART I > Section 2: Annual leave",
        "PART I > Section 3",
    ]
    assert fixed_chunks(items[:1], CharTokenizer(), config(100))[0].content == chunks[0].content


def test_merged_sections_keep_a_plain_label() -> None:
    items = [noted("1. One.", "Short title."), noted("2. Two.", "Leave.")]

    [chunk] = structure_chunks(items, CharTokenizer(), structure(100, min_tokens=50))

    assert chunk.section_path == "PART I > Sections 1-2"


def test_a_margin_title_drops_a_citation_after_it() -> None:
    assert margin_title(noted("5A. Where", "Employer to inform member. [§ 3,8 of 1971.]")) == (
        "Employer to inform member"
    )
    assert margin_title(noted("5. Text", "[§ 2,1 of 1985.]")) is None
    assert margin_title(item("5. Text", 1)) is None
    assert item_text(item(" 5. Text ", 1)) == "5. Text"
