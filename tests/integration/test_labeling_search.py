import psycopg
import pytest

from integration.fakes import LetterEmbedder
from verity_rag.config import ChunkingConfig
from verity_rag.evals.labeling import dense_candidates, keyword_candidates
from verity_rag.ingest.fetch import Source
from verity_rag.ingest.index import index_document

pytestmark = pytest.mark.integration

CHUNKING = ChunkingConfig(max_tokens=200, overlap_tokens=0, chunker_version="test-v1")


def add(connection: psycopg.Connection, source_id: str, page: int, text: str) -> None:
    source = Source(
        id=source_id, title=source_id, publisher="p", url=f"https://x/{source_id}.pdf",
        language="en", license="public",
    )  # fmt: skip
    item = {
        "type": "text",
        "text": text,
        "section_path": [],
        "provenance": [{"page_no": page, "bbox": [0.0, 0.0, 1.0, 1.0]}],
    }
    normalized = {"sha256": source_id[0] * 64, "page_count": page, "items": [item]}
    embedder = LetterEmbedder()
    index_document(
        connection, source, normalized, tokenizer=embedder, embedder=embedder, chunking=CHUNKING
    )
    connection.commit()


def test_keyword_candidates_match_any_stemmed_word(connection: psycopg.Connection) -> None:
    add(connection, "epf-act", 10, "A male member attains the age of fifty-five years.")
    add(connection, "shop-act", 3, "Every shop shall be closed on Sunday.")

    found = keyword_candidates(connection, "At what ages can members retire?", 5, "test-v1")

    assert [(c.document, c.page_start) for c in found] == [("epf-act", 10)]
    assert found[0].method == "keyword"
    assert keyword_candidates(connection, "the of and", 5, "test-v1") == []  # stop words only


def test_dense_candidates_rank_by_similarity(connection: psycopg.Connection) -> None:
    add(connection, "epf-act", 10, "aaaa aaaa")
    add(connection, "shop-act", 3, "zzzz zzzz")

    found = dense_candidates(connection, LetterEmbedder(), "zz", 2, "test-v1")

    assert [c.document for c in found] == ["shop-act", "epf-act"]
    assert found[0].score > found[1].score
