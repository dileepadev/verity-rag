"""Agentic retrieval: the tools, the loop's budget, and what comes out of it."""

import json
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import httpx2
import openai
import pytest

from verity_rag.config import DEFAULT_CONFIG_PATH, AgentConfig, Settings, load_settings
from verity_rag.llm import Completion, ToolCall, Usage
from verity_rag.retrieval import find as find_module
from verity_rag.retrieval.agent import gather
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.find import Finder
from verity_rag.retrieval.route import asks_several_things
from verity_rag.retrieval.sections import Section
from verity_rag.retrieval.tools import TOOLS, Toolbox, excerpt

REPO_ROOT = Path(__file__).resolve().parents[3]


def chunk(chunk_id: str, content: str = "text", section: str | None = "Part I") -> RetrievedChunk:
    return RetrievedChunk(chunk_id, "leave-act", "Leave Act", section, 1, 2, content, None)


class FakeSections:
    def outline(self, document: str) -> list[Section]:
        return (
            [Section("Part I", 1, 2), Section("Part II", 3, 9)] if document == "leave-act" else []
        )

    def read(self, document: str, section_path: str) -> list[RetrievedChunk]:
        if (document, section_path) != ("leave-act", "Part II"):
            return []
        return [chunk("r1", "one two three", "Part II"), chunk("r2", "four five six", "Part II")]


class ScriptedClient:
    """Replies with the scripted turns: tool calls, or the final text."""

    def __init__(self, *turns: str | list[tuple[str, dict[str, Any]]] | Exception) -> None:
        self.turns = list(turns)
        self.seen: list[list[Any]] = []

    def complete(self, role: str, messages: Sequence[Any], tools: Sequence[Any] = ()) -> Completion:
        assert (role, list(tools)) == ("small", TOOLS)
        self.seen.append(list(messages))
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        if isinstance(turn, str):
            return Completion(role, "m", turn, "stop", Usage(10, 2), False)
        calls = tuple(
            ToolCall(f"c{n}", name, json.dumps(arguments))
            for n, (name, arguments) in enumerate(turn)
        )
        return Completion(role, "m", "", "tool_calls", Usage(10, 2), False, calls)


@pytest.fixture
def settings() -> Settings:
    base = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)
    return base.model_copy(update={"agent": base.agent.model_copy(update={"enabled": True})})


@pytest.fixture
def config(settings: Settings) -> AgentConfig:
    return settings.agent


def toolbox(config: AgentConfig, *results: RetrievedChunk) -> Toolbox:
    return Toolbox(
        search=lambda _query: list(results),
        sections=FakeSections(),
        config=config,
        count_tokens=lambda text: len(text.split()),
    )


def test_a_search_shows_each_passage_with_an_id_it_keeps(config: AgentConfig) -> None:
    dated = replace(chunk("a", "seven days of leave"), effective_date=date(2024, 5, 1))
    box = toolbox(config, dated, chunk("b", section=None))

    first = box.run("search", '{"query": "leave"}')
    again = box.run("search", '{"query": "other words"}')

    assert "seven days of leave" in first
    assert again.splitlines()[:2] == [first.splitlines()[0], "(already shown)"]
    assert first.splitlines()[0] == ("[P1] leave-act | Part I | pp. 1-2 | in force from 2024-05-01")
    assert "[P2] leave-act | pp. 1-2" in first
    assert {name: c.chunk_id for name, c in box.found.items()} == {"P1": "a", "P2": "b"}


def test_sections_are_listed_and_read_up_to_the_limit(config: AgentConfig) -> None:
    box = toolbox(config.model_copy(update={"section_tokens": 12}))

    assert box.run("list_sections", '{"document": "leave-act"}') == (
        "Part I (p. 1)\nPart II (p. 3)"
    )
    read = box.run("read_section", '{"document": "leave-act", "section_path": "Part II"}')

    assert "one two three" in read
    assert read.endswith("(1 more not shown: search instead)")


@pytest.mark.parametrize(
    ("name", "arguments", "reply"),
    [
        ("search", "{not json", "The arguments aren't valid JSON."),
        ("search", '{"query": " "}', "No tool 'search' with these arguments."),
        ("delete_all", "{}", "No tool 'delete_all' with these arguments."),
        ("list_sections", '{"document": "x"}', "No document 'x'."),
        ("read_section", '{"document": "leave-act", "section_path": "?"}', "No section '?'"),
    ],
)
def test_a_wrong_call_says_what_was_wrong(
    config: AgentConfig, name: str, arguments: str, reply: str
) -> None:
    assert toolbox(config).run(name, arguments).startswith(reply)


def test_an_excerpt_is_the_part_that_matches_the_query() -> None:
    content = "one two three four maternity leave five six seven"

    assert excerpt(content, "maternity leave", 3) == "... four maternity leave ..."
    assert excerpt(content, "nothing here", 3) == "one two three ..."
    assert excerpt("short text", "query", 3) == "short text"


def test_the_agent_searches_then_names_its_passages(config: AgentConfig) -> None:
    client = ScriptedClient([("search", {"query": "leave"})], "P2, P1 and P9")
    box = toolbox(config, chunk("a"), chunk("b"), chunk("c"))

    search = gather(client, config, " How much leave? ", box, REPO_ROOT)

    assert [c.chunk_id for c in search.chosen] == ["b", "a"]
    assert [c.chunk_id for c in search.others] == ["c"]
    assert (search.tools, search.declined, len(search.completions)) == (["search"], False, 2)
    system, user, assistant, tool = client.seen[1]
    assert f"You have {config.max_tool_calls} tool calls" in system["content"]
    assert user["content"] == "How much leave?"
    assert assistant["tool_calls"][0]["function"]["name"] == "search"
    assert tool["tool_call_id"] == "c0"


def test_the_agent_can_decline(config: AgentConfig) -> None:
    client = ScriptedClient([("search", {"query": "rent"})], "NO_ANSWER")

    search = gather(client, config, "Rent?", toolbox(config, chunk("a")), REPO_ROOT)

    assert search.declined
    assert search.chosen == []


def test_the_tool_calls_run_out(config: AgentConfig) -> None:
    config = config.model_copy(update={"max_tool_calls": 2})
    three = [("search", {"query": str(n)}) for n in range(3)]
    client = ScriptedClient(three, [("search", {"query": "more"})])

    search = gather(client, config, "Q?", toolbox(config, chunk("a")), REPO_ROOT)

    assert search.tools == ["search", "search"]  # the third call wasn't run
    assert client.seen[1][-1]["content"].startswith("No tool calls left.")
    assert client.turns == []  # one more turn to choose, then it ends
    assert [c.chunk_id for c in search.others] == ["a"]


def test_the_context_budget_ends_the_search(config: AgentConfig) -> None:
    config = config.model_copy(update={"context_tokens": 5})
    client = ScriptedClient([("search", {"query": "leave"})], "P1")

    gather(client, config, "Q?", toolbox(config, chunk("a", "word " * 9)), REPO_ROOT)

    assert "No tool calls left." in client.seen[1][-1]["content"]


def rejected() -> openai.BadRequestError:
    request = httpx2.Request("POST", "https://llm.test/v1/chat/completions")
    return openai.BadRequestError(
        "tool_use_failed", response=httpx2.Response(400, request=request), body=None
    )


def test_a_reply_the_provider_rejects_is_asked_for_again(config: AgentConfig) -> None:
    client = ScriptedClient(rejected(), [("search", {"query": "leave"})], rejected(), "P1")

    search = gather(client, config, "Q?", toolbox(config, chunk("a")), REPO_ROOT)

    assert [c.chunk_id for c in search.chosen] == ["a"]
    assert (search.tools, search.rejected) == (["search"], 2)
    assert "rejected" in client.seen[1][-1]["content"]


def test_the_search_goes_on_with_what_it_found_after_the_last_retry(config: AgentConfig) -> None:
    config = config.model_copy(update={"retries": 1})
    client = ScriptedClient([("search", {"query": "leave"})], rejected(), rejected())

    search = gather(client, config, "Q?", toolbox(config, chunk("a")), REPO_ROOT)

    assert [c.chunk_id for c in search.others] == ["a"]
    assert not search.declined


class FakeReranker:
    """Scores a passage by its length."""

    def score(self, _question: str, passages: Sequence[str]) -> list[float]:
        return [float(len(passage)) for passage in passages]


def finder(settings: Settings, client: ScriptedClient | None) -> Finder:
    return Finder(
        connection=None,  # type: ignore[arg-type]  # the search is replaced
        embedder=None,  # type: ignore[arg-type]
        settings=settings,
        count_tokens=lambda text: len(text.split()),
        reranker=FakeReranker(),
        client=client,
        root=REPO_ROOT,
    )


def test_chosen_passages_come_first_with_scores_for_the_question(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = [chunk("a", "x"), chunk("b", "xx"), chunk("c", "xxx"), chunk("d", "xxxx")]
    monkeypatch.setattr(find_module, "retrieve", lambda *_args: results)
    client = ScriptedClient([("search", {"query": "leave"})], "P1 P2")

    found = finder(settings, client).find("How much leave?", 3)

    assert [c.chunk_id for c in found.chunks] == ["b", "a", "d"]
    assert [c.rerank_score for c in found.chunks] == [2.0, 1.0, 4.0]
    assert found.search is not None
    assert found.search.tools == ["search"]


def test_a_declined_search_finds_nothing(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(find_module, "retrieve", lambda *_args: [chunk("a")])
    client = ScriptedClient([("search", {"query": "rent"})], "NO_ANSWER")

    assert finder(settings, client).find("Rent?", 3).chunks == []


def test_the_fixed_pipeline_is_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(find_module, "retrieve", lambda *_args: [chunk("a")])

    found = finder(load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH), None).find("Q?", 3)

    assert [c.chunk_id for c in found.chunks] == ["a"]
    assert found.search is None


def test_agentic_retrieval_needs_a_client(settings: Settings) -> None:
    with pytest.raises(ValueError, match="needs an LLM client"):
        finder(settings, None).find("Q?", 3)


@pytest.mark.parametrize(
    ("question", "several"),
    [
        ("Am I owed gratuity, and how is it calculated?", True),
        ("Which accidents have to be reported, and to whom?", True),
        ("Is my nomination valid? Can I change it?", True),
        ("Do I have to pay income tax on my EPF money?", False),
        ("What age do men and women have to reach?", False),
        ("Can a factory manager and her deputy work at night?", False),
    ],
)
def test_the_router_finds_questions_that_ask_for_several_things(
    question: str, several: bool
) -> None:
    assert asks_several_things(question) is several


def test_routed_questions_only_use_the_agent_when_they_ask_for_several_things(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(find_module, "retrieve", lambda *_args: [chunk("a")])
    agent = settings.agent.model_copy(update={"route": "several"})
    client = ScriptedClient([("search", {"query": "leave"})], "P1")
    routed = finder(settings.model_copy(update={"agent": agent}), client)

    assert routed.find("How much leave?", 3).search is None
    assert routed.find("How much leave, and who pays?", 3).search is not None
