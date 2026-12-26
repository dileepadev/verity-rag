"""The MCP server, called through the SDK's in-memory client: no process, models or database."""

import asyncio
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from mcp import Client

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.mcp_server import Library, Passage, create_server
from verity_rag.retrieval.dense import RetrievedChunk

SETTINGS = load_settings(Path(__file__).resolve().parents[2] / DEFAULT_CONFIG_PATH)
TEXT = "filler " * 200 + "thirty thousand rupees a month"


class FakeLibrary(Library):
    """Holds one passage."""

    def search(self, question: str) -> list[RetrievedChunk]:
        return [
            RetrievedChunk(
                "id1", "wage-act", "Wage Act", "Section 2", 2, 3, TEXT, 0.1, None, date(2025, 4, 1)
            )
        ]

    def passage(self, passage_id: str) -> Passage | None:
        if passage_id != "id1":
            return None
        return Passage(
            passage_id="id1",
            document="Wage Act",
            section="Section 2",
            page_start=2,
            page_end=3,
            effective_date=date(2025, 4, 1),
            url="https://example.gov/wage-act.pdf",
            text=TEXT,
        )


def call(tool: str, **arguments: Any) -> Any:
    async def run() -> Any:
        async with Client(create_server(FakeLibrary(SETTINGS))) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def test_the_server_has_two_read_only_tools() -> None:
    async def run() -> Any:
        async with Client(create_server(FakeLibrary(SETTINGS))) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(run())

    assert [tool.name for tool in tools] == ["search_regulations", "get_passage"]
    assert all(tool.annotations.read_only_hint for tool in tools)


def test_a_search_returns_passages_with_the_part_that_matches() -> None:
    result = call("search_regulations", question="How many rupees a month?")

    [hit] = result.structured_content["result"]
    assert hit["passage_id"] == "id1"
    assert (hit["document"], hit["section"], hit["page_start"]) == ("Wage Act", "Section 2", 2)
    assert hit["effective_date"] == "2025-04-01"
    assert hit["excerpt"].endswith("thirty thousand rupees a month")
    assert len(hit["excerpt"]) < len(TEXT)


def test_a_passage_is_returned_whole() -> None:
    passage = call("get_passage", passage_id="id1").structured_content

    assert passage["text"] == TEXT
    assert passage["url"] == "https://example.gov/wage-act.pdf"


def test_an_unknown_passage_says_so() -> None:
    result = call("get_passage", passage_id="id9")

    assert result.is_error
    assert "No passage 'id9'" in result.content[0].text


@pytest.mark.parametrize("question", ["", "   ", "x" * 1001])
def test_empty_and_long_questions_are_refused(question: str) -> None:
    assert call("search_regulations", question=question).is_error
