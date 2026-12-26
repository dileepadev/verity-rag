import json
from pathlib import Path
from typing import Any

import psycopg
import pytest

from integration.fakes import LetterEmbedder
from verity_rag.config import ChunkingConfig, RetrievalConfig
from verity_rag.ingest.fetch import Source
from verity_rag.ingest.index import document_id, index_corpus, index_document
from verity_rag.retrieval.dense import dense_search
from verity_rag.retrieval.keyword import keyword_search
from verity_rag.retrieval.search import search
from verity_rag.retrieval.sections import Section, list_sections, read_section

pytestmark = pytest.mark.integration

CHUNKING = ChunkingConfig(max_tokens=21, overlap_tokens=0, chunker_version="test-v1")


def source(source_id: str, supersedes: str | None = None) -> Source:
    return Source(
        id=source_id,
        title=f"{source_id.title()} Act",
        publisher="Department of Labour",
        url=f"https://example.gov/{source_id}.pdf",
        language="en",
        supersedes=supersedes,
        license="public",
    )


def normalized(sha: str, *texts: str) -> dict[str, Any]:
    items = [
        {
            "type": "text",
            "text": text,
            "section_path": ["Part I"],
            "provenance": [{"page_no": page, "bbox": [0.0, 0.0, 1.0, 1.0]}],
        }
        for page, text in enumerate(texts, start=1)
    ]
    return {"sha256": sha * 64, "page_count": len(texts), "items": items}


def index(
    conn: psycopg.Connection,
    src: Source,
    doc: dict[str, Any],
    chunking: ChunkingConfig = CHUNKING,
) -> str:
    embedder = LetterEmbedder()
    result = index_document(
        conn, src, doc, tokenizer=embedder, embedder=embedder, chunking=chunking
    )
    conn.commit()
    return result.status


def test_index_stores_chunks_and_search_ranks_the_nearest_first(
    connection: psycopg.Connection,
) -> None:
    index(connection, source("leave"), normalized("a", "a" * 20, "z" * 20))

    found = dense_search(connection, LetterEmbedder(), "zzz", 2, "test-v1")

    assert [chunk.content for chunk in found] == ["z" * 20, "a" * 20]
    assert [(chunk.page_start, chunk.page_end) for chunk in found] == [(2, 2), (1, 1)]
    assert found[0].title == "Leave Act"
    assert found[0].section_path == "Part I"
    assert found[0].distance is not None and found[1].distance is not None
    assert found[0].distance < found[1].distance


def test_unchanged_documents_are_skipped_and_changed_ones_replaced(
    connection: psycopg.Connection,
) -> None:
    assert index(connection, source("leave"), normalized("a", "aaaa")) == "indexed"
    assert index(connection, source("leave"), normalized("a", "aaaa")) == "skipped"
    assert index(connection, source("leave"), normalized("b", "bbbb", "cccc")) == "indexed"

    rows = connection.execute("SELECT content FROM chunks ORDER BY content").fetchall()
    assert rows == [("bbbb\ncccc",)]


def test_superseded_documents_are_left_out(connection: psycopg.Connection, tmp_path: Path) -> None:
    old, new = source("leave-1999"), source("leave-2024", supersedes="leave-1999")
    for src, sha in ((old, "a"), (new, "b")):
        folder = tmp_path / src.id
        folder.mkdir()
        (folder / "normalized.json").write_text(
            json.dumps(normalized(sha, "kkkk")), encoding="utf-8"
        )

    results = index_corpus(
        connection,
        [old, new],
        tmp_path,
        model_factory=LetterEmbedder,
        model_name="fake-letters",
        chunking=CHUNKING,
    )
    connection.commit()

    assert {key: getattr(value, "status", value) for key, value in results.items()} == {
        "leave-1999": "indexed",
        "leave-2024": "indexed",
    }
    found = dense_search(connection, LetterEmbedder(), "kkkk", 5, "test-v1")
    assert [chunk.source_id for chunk in found] == ["leave-2024"]
    superseded_by = connection.execute(
        "SELECT superseded_by FROM documents WHERE id = %s", (document_id(old.id),)
    ).fetchone()
    assert superseded_by == (document_id(new.id),)


def test_a_documents_sections_are_listed_and_read(connection: psycopg.Connection) -> None:
    doc = normalized("a", "a" * 20, "b" * 20, "c" * 20)
    doc["items"][2]["section_path"] = ["Part II"]
    index(connection, source("leave"), doc)
    index(connection, source("wages"), normalized("b", "w" * 20))

    assert list_sections(connection, "leave", "test-v1") == [
        Section("Part I", 1, 2),
        Section("Part II", 3, 3),
    ]
    read = read_section(connection, "leave", "Part I", "test-v1")
    assert [chunk.content for chunk in read] == ["a" * 20, "b" * 20]
    assert read[0].distance is None
    assert read_section(connection, "leave", "Part IX", "test-v1") == []
    assert list_sections(connection, "leave", "other-v1") == []


def test_a_second_corpus_run_loads_no_model(connection: psycopg.Connection, tmp_path: Path) -> None:
    folder = tmp_path / "leave"
    folder.mkdir()
    (folder / "normalized.json").write_text(json.dumps(normalized("a", "aaaa")), encoding="utf-8")
    loads: list[int] = []

    def factory() -> LetterEmbedder:
        loads.append(1)
        return LetterEmbedder()

    for _ in range(2):
        index_corpus(
            connection,
            [source("leave")],
            tmp_path,
            model_factory=factory,
            model_name="fake-letters",
            chunking=CHUNKING,
        )
        connection.commit()

    assert loads == [1]


STRUCTURE = ChunkingConfig(
    strategy="structure",
    max_tokens=40,
    overlap_tokens=0,
    min_tokens=0,
    contextual_headers=True,
    chunker_version="test-s1",
)


def test_versions_live_side_by_side_and_search_reads_one(connection: psycopg.Connection) -> None:
    doc = normalized("a", "1. Leave is ten days.", "2. Wages are paid monthly.")
    index(connection, source("leave"), doc)
    index(connection, source("leave"), doc, STRUCTURE)

    rows = connection.execute("SELECT chunker_version, count(*) FROM chunks GROUP BY 1").fetchall()
    versions: dict[str, int] = dict(rows)
    assert versions.keys() == {"test-s1+ctx", "test-v1"}
    assert versions["test-s1+ctx"] == 2  # one chunk per section
    assert index(connection, source("leave"), doc, STRUCTURE) == "skipped"

    fixed = dense_search(connection, LetterEmbedder(), "wages", 5, "test-v1")
    structure = dense_search(connection, LetterEmbedder(), "wages", 5, "test-s1+ctx")
    assert len(fixed) == versions["test-v1"]
    assert len(structure) == 2
    assert structure[0].section_path == "Part I > Section 2"


def test_headers_are_stored_and_keyword_indexed(connection: psycopg.Connection) -> None:
    index(connection, source("leave"), normalized("a", "1. Leave is ten days."), STRUCTURE)

    row = connection.execute(
        "SELECT context_header, tsv @@ to_tsquery('english', 'part') FROM chunks"
    ).fetchone()
    assert row == ("Leave Act > Part I > Section 1", True)


def test_a_new_file_replaces_every_version(connection: psycopg.Connection) -> None:
    index(connection, source("leave"), normalized("a", "aaaa"))
    index(connection, source("leave"), normalized("a", "aaaa"), STRUCTURE)

    index(connection, source("leave"), normalized("b", "bbbb"))

    rows = connection.execute("SELECT chunker_version, content FROM chunks").fetchall()
    assert rows == [("test-v1", "bbbb")]


def test_keyword_search_finds_exact_terms_and_section_numbers(
    connection: psycopg.Connection,
) -> None:
    doc = normalized("a", "12. Gratuity is paid.", "13. Leave is given.", "14. Wages are paid.")
    index(connection, source("leave"), doc, STRUCTURE)

    found = keyword_search(connection, "When is a gratuity paid?", 5, "test-s1+ctx")

    assert [chunk.content for chunk in found] == ["12. Gratuity is paid.", "14. Wages are paid."]
    assert found[0].distance is None
    assert keyword_search(connection, "section 13", 5, "test-s1+ctx")[0].content.startswith("13.")
    assert keyword_search(connection, "gratuity", 5, "test-v1") == []  # another version
    assert keyword_search(connection, "the of", 5, "test-s1+ctx") == []  # stop words only


def test_hybrid_search_fuses_dense_and_keyword_results(connection: psycopg.Connection) -> None:
    doc = normalized("a", "1. Gratuity is paid.", "2. zzzz zzzz.")
    index(connection, source("leave"), doc, STRUCTURE)
    hybrid = RetrievalConfig(mode="hybrid", dense_top_k=2, candidates=5)

    found = search(connection, LetterEmbedder(), "zzz gratuity", 2, hybrid, "test-s1+ctx")

    assert {chunk.content for chunk in found} == {"1. Gratuity is paid.", "2. zzzz zzzz."}
