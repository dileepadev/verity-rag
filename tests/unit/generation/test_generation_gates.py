from collections.abc import Sequence
from datetime import date
from pathlib import Path

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import DEFAULT_CONFIG_PATH, Settings, load_settings, merge
from verity_rag.generation.context import assemble, both_ends
from verity_rag.generation.generator import format_sources
from verity_rag.generation.pipeline import confident, respond
from verity_rag.llm import Completion, Usage
from verity_rag.retrieval.dense import RetrievedChunk

REPO_ROOT = Path(__file__).resolve().parents[3]


def chunk(
    chunk_id: str,
    page: int = 1,
    path: str | None = "Section 1",
    source: str = "act",
    score: float | None = None,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id,
        source,
        "Wages Act",
        path,
        page,
        page,
        f"text {chunk_id}",
        0.1,
        None,
        date(2021, 3, 1),
        score,
    )


def words(text: str) -> int:
    return len(text.split())


def test_both_ends_puts_the_strongest_first_and_last() -> None:
    assert both_ends([1, 2, 3, 4, 5]) == [1, 3, 5, 4, 2]
    assert both_ends([1, 2]) == [1, 2]
    assert both_ends([]) == []


def test_adjacent_chunks_of_one_section_merge_in_page_order() -> None:
    chunks = [chunk("a", page=3), chunk("b", page=7, path="Section 9"), chunk("c", page=2)]

    sources = assemble(chunks, budget_tokens=100, count_tokens=words)

    assert [source.chunk_id for source in sources] == ["a+c", "b"]
    assert sources[0].content == "text c\ntext a"
    assert (sources[0].page_start, sources[0].page_end) == (2, 3)


def test_chunks_past_the_budget_are_skipped() -> None:
    chunks = [chunk("a", page=1), chunk("b", page=5, path="x"), chunk("c", page=9, path="y")]

    sources = assemble(chunks, budget_tokens=4, count_tokens=words)  # two chunks fit

    assert [source.chunk_id for source in sources] == ["a", "b"]


def test_assembled_sources_show_the_date_in_force() -> None:
    assert "| p. 1 | in force from 2021-03-01\n" in format_sources([chunk("a")], dates=True)
    assert "in force" not in format_sources([chunk("a")])


def settings_with(**sections: dict[str, object]) -> Settings:
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)
    return Settings.model_validate(merge(settings.model_dump(mode="json"), sections))


class ScriptedClient:
    """Replies with the next text for each call, and records the roles asked."""

    def __init__(self, *texts: str) -> None:
        self.texts = list(texts)
        self.roles: list[str] = []

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        self.roles.append(role)
        return Completion(role, "model", self.texts.pop(0), "stop", Usage(10, 5), cached=False)


def test_gate_1_declines_weak_retrieval_without_a_call() -> None:
    settings = settings_with(
        rerank={"enabled": True},
        abstention={"enabled": True, "top_score_min": 0.5, "passage_score_min": 0.2},
    )
    client = ScriptedClient()
    weak = [chunk("a", score=0.4), chunk("b", score=0.3)]

    response = respond(client, settings, "q", weak, words, REPO_ROOT)

    assert (response.text, response.abstained, response.gate) == ("NO_ANSWER", True, "retrieval")
    assert client.roles == []
    strong = [chunk("a", score=0.9), chunk("b", score=0.3)]
    assert confident(strong, settings.abstention)
    assert not confident([chunk("a", score=0.9), chunk("b", score=0.1)], settings.abstention)
    assert not confident([chunk("a")], settings.abstention)  # no rerank scores


def test_gate_2_is_the_model_declining() -> None:
    response = respond(ScriptedClient("NO_ANSWER"), settings_with(), "q", [chunk("a")], words)

    assert (response.abstained, response.gate, response.verification) == (True, "model", None)


def test_gate_3_replaces_a_poorly_supported_answer() -> None:
    settings = settings_with(verification={"enabled": True, "max_unsupported": 0.3})
    answer = "Ten days [S1]. Paid monthly [S1]."
    client = ScriptedClient(answer, '{"P1": "supported", "P2": "unsupported"}')

    response = respond(client, settings, "q", [chunk("a")], words, REPO_ROOT)

    assert (response.text, response.abstained, response.gate) == ("NO_ANSWER", True, "verifier")
    assert response.draft == answer
    assert client.roles == ["generator", "small"]
    assert response.verification is not None
    assert response.verification.unsupported_share == 0.5


def test_a_supported_answer_passes_gate_3() -> None:
    settings = settings_with(verification={"enabled": True})
    client = ScriptedClient("Ten days [S1].", '{"P1": "partial"}')

    response = respond(client, settings, "q", [chunk("a")], words, REPO_ROOT)

    assert (response.text, response.abstained, response.gate) == ("Ten days [S1].", False, None)
