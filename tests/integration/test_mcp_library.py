import psycopg
import pytest

from integration.fakes import LetterEmbedder
from integration.test_index_and_search import index, normalized, source
from verity_rag.config import DEFAULT_CONFIG_PATH, ChunkingConfig, load_settings
from verity_rag.mcp_server import Library, Models, _read_only

pytestmark = pytest.mark.integration

CHUNKING = ChunkingConfig(max_tokens=21, overlap_tokens=0, chunker_version="test-v1")


def test_a_search_leads_to_the_whole_passage(connection: psycopg.Connection) -> None:
    index(connection, source("leave"), normalized("a", "a" * 20, "z" * 20), CHUNKING)
    settings = load_settings(DEFAULT_CONFIG_PATH).model_copy(update={"chunking": CHUNKING})
    library = Library(settings, load=lambda _settings: Models(LetterEmbedder(), None))

    [first, _] = library.search("zzz")
    passage = library.passage(first.chunk_id)

    assert passage is not None
    assert (passage.text, passage.document, passage.page_start) == ("z" * 20, "Leave Act", 2)
    assert passage.url == "https://example.gov/leave.pdf"
    assert library.passage("not-an-id") is None


def test_the_server_cannot_write(connection: psycopg.Connection) -> None:
    with _read_only() as read_only, pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        read_only.execute("DELETE FROM documents")
