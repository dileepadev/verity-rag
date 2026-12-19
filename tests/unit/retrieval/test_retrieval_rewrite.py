from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.llm import Completion, Usage
from verity_rag.retrieval import search as search_module
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.rewrite import Rewriter, parse_queries
from verity_rag.retrieval.search import retrieve

REPO_ROOT = Path(__file__).resolve().parents[3]
SETTINGS = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)


class FakeClient:
    def __init__(self, text: str) -> None:
        self.text = text
        self.prompts: list[str] = []

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        self.prompts.append(str(messages[0]["content"]))
        return Completion(role, "small-model", self.text, "stop", Usage(10, 5), cached=False)


def rewriter(text: str) -> tuple[Rewriter, FakeClient]:
    client = FakeClient(text)
    return Rewriter(client, SETTINGS.rewrite, REPO_ROOT), client


def test_the_question_comes_first_then_new_queries() -> None:
    found, client = rewriter('{"queries": ["EPF withdrawal age", "how old for EPF", "x", "y"]}')

    queries = found.queries("How old must I be for EPF?")

    assert queries == ["How old must I be for EPF?", "EPF withdrawal age", "how old for EPF", "x"]
    assert "Write at most 3 queries" in client.prompts[0]


def test_short_questions_are_not_rewritten() -> None:
    found, client = rewriter('{"queries": ["gratuity"]}')

    assert found.queries("gratuity rate") == ["gratuity rate"]
    assert client.prompts == []


@pytest.mark.parametrize("text", ["sorry", '{"queries": "one"}', "{not json}", '["a"]'])
def test_an_unreadable_reply_searches_the_question_alone(text: str) -> None:
    found, _ = rewriter(text)

    assert parse_queries(text) == []
    assert found.queries("How long is maternity leave here?") == [
        "How long is maternity leave here?"
    ]


def chunk(chunk_id: str) -> RetrievedChunk:
    return RetrievedChunk(chunk_id, "act", "Act", None, 1, 1, chunk_id, 0.1)


def test_retrieve_fuses_the_lists_of_every_query(monkeypatch: pytest.MonkeyPatch) -> None:
    lists = {"question one two three": [chunk("a"), chunk("b")], "q2": [chunk("c"), chunk("b")]}

    def fake_search(*args: Any) -> list[RetrievedChunk]:
        return lists[args[2]]

    monkeypatch.setattr(search_module, "search", fake_search)
    found, _ = rewriter('{"queries": ["q2"]}')

    chunks = retrieve(None, None, "question one two three", 3, SETTINGS, None, found)  # type: ignore[arg-type]

    assert [c.chunk_id for c in chunks] == ["b", "a", "c"]  # b is in both lists
