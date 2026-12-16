from collections.abc import Sequence
from pathlib import Path

from openai.types.chat import ChatCompletionMessageParam

from verity_rag.ask import format_answer
from verity_rag.config import GenerationConfig
from verity_rag.generation.generator import Answer, build_prompt, format_sources, generate, pages
from verity_rag.llm import Completion, Usage
from verity_rag.retrieval.dense import RetrievedChunk

REPO_ROOT = Path(__file__).resolve().parents[3]


def chunk(
    content: str, start: int = 3, end: int = 3, path: str | None = "Part II"
) -> RetrievedChunk:
    return RetrievedChunk("c1", "act", "Shop Act", path, start, end, content, 0.1)


class FakeClient:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls: list[tuple[str, list[ChatCompletionMessageParam]]] = []

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        self.calls.append((role, list(messages)))
        return Completion(role, "model-x", self.text, "stop", Usage(100, 20, 5), cached=False)


def test_sources_are_labelled_in_order_with_title_section_and_pages() -> None:
    text = format_sources([chunk("first"), chunk("second", 4, 5, None)])

    assert text == "[S1] Shop Act | Part II | p. 3\nfirst\n\n[S2] Shop Act | pp. 4-5\nsecond"
    assert pages(chunk("x", 4, 5)) == "pp. 4-5"


def test_prompt_keeps_braces_in_sources() -> None:
    prompt = build_prompt("Q: {question}\n{sources}", " Why? ", [chunk("a {weird} text")])

    assert prompt.startswith("Q: Why?\n[S1]")
    assert "a {weird} text" in prompt


def test_generate_uses_the_prompt_file_and_the_configured_role() -> None:
    config = GenerationConfig(
        role="generator", prompt=Path("src/verity_rag/generation/prompts/answer_v1.md")
    )
    client = FakeClient(" Ten days [S1]. ")

    answer = generate(client, config, "How many days?", [chunk("ten days")], REPO_ROOT)

    role, messages = client.calls[0]
    assert role == "generator"
    content = str(messages[0]["content"])
    assert "## Question\n\nHow many days?" in content
    assert "[S1] Shop Act | Part II | p. 3\nten days" in content
    assert "{sources}" not in content
    assert answer.text == "Ten days [S1]."


def test_answer_output_lists_sources_model_and_tokens() -> None:
    sources = [chunk("x"), chunk("y", 4, 5, None)]
    completion = Completion(
        "generator", "model-x", "Ten days [S1].", "stop", Usage(100, 20, 5), True
    )

    text = format_answer(Answer("Ten days [S1].", sources, completion))

    assert text.splitlines() == [
        "Ten days [S1].",
        "",
        "Sources:",
        "  [S1] Shop Act > Part II, p. 3",
        "  [S2] Shop Act, pp. 4-5",
        "",
        "Model: model-x, cached. Tokens: 100 in, 20 out (5 reasoning).",
    ]


def test_answer_output_without_usage() -> None:
    completion = Completion("generator", "model-x", "Hi", "stop", None, False)

    assert format_answer(Answer("Hi", [], completion)).endswith("Tokens: unknown.\n")
