"""The API over the fixture corpus: real Postgres, chunking, search, gates and prompts, with
fake models and recorded LLM replies (docs/design.md §13).

A changed prompt, model or fixture needs new recordings. With `make up` and a GROQ_API_KEY:

    RECORD_LLM=1 uv run pytest --no-cov tests/integration/test_api_pipeline.py
"""

import json
import os
import re
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import httpx2
import psycopg
import pytest
from fastapi.testclient import TestClient

from integration.fakes import LetterEmbedder
from verity_rag.api.app import create_app
from verity_rag.api.engine import Engine, serving_settings
from verity_rag.config import Settings
from verity_rag.db.session import connection_pool
from verity_rag.ingest.fetch import load_sources
from verity_rag.ingest.index import index_corpus
from verity_rag.llm import LLMClient
from verity_rag.pages import LocalPages

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[1] / "fixtures" / "corpus"
RECORD = os.environ.get("RECORD_LLM") == "1"


class WordReranker:
    """The share of the question's longer words that a passage contains."""

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        words = set(re.findall(r"[a-z]{4,}", question.lower()))
        return [len(words & set(re.findall(r"[a-z]{4,}", t.lower()))) / len(words) for t in texts]


def not_recorded(request: httpx2.Request) -> httpx2.Response:
    raise AssertionError("This LLM call has no recording; see the top of this file")


def llm_client(settings: Settings) -> LLMClient:
    cache = settings.llm.cache.model_copy(update={"enabled": True, "dir": CORPUS / "replies"})
    config = settings.llm.model_copy(update={"cache": cache, "max_retries": 0})
    if RECORD:
        return LLMClient(config)
    offline = httpx2.Client(transport=httpx2.MockTransport(not_recorded))
    return LLMClient(config, api_key="recorded", http_client=offline)


def start(database: str, **api: object) -> Engine:
    settings = serving_settings()
    gate = {"top_score_min": 0.03, "passage_score_min": 0.03}  # WordReranker scores 0 to 1
    settings = settings.model_copy(
        update={
            "api": settings.api.model_copy(update=api),
            "abstention": settings.abstention.model_copy(update=gate),
        }
    )
    return Engine(
        settings=settings,
        pool=connection_pool(database, max_size=2),
        embedder=LetterEmbedder(),
        client=llm_client(settings),
        count_tokens=lambda text: len(text) // 4,
        reranker=WordReranker(),
        pages=LocalPages(CORPUS / "pages", "webp"),
    )


@pytest.fixture
def index(connection: psycopg.Connection) -> psycopg.Connection:
    """The fixture corpus, indexed as the served pipeline expects it."""
    settings = serving_settings()
    results = index_corpus(
        connection,
        load_sources(CORPUS / "sources.yaml", ["example.org"]),
        CORPUS / "parsed",
        model_factory=LetterEmbedder,
        model_name=settings.embedding.model,
        chunking=settings.chunking,
    )
    connection.execute("TRUNCATE queries, daily_usage CASCADE")
    connection.commit()
    assert all(not isinstance(result, Exception) for result in results.values())
    return connection


@pytest.fixture
def client(index: psycopg.Connection, database: str) -> Iterator[TestClient]:
    with TestClient(create_app(start(database))) as test_client:
        yield test_client


def ask(client: TestClient, question: str) -> dict[str, Any]:
    """The final payload."""
    response = client.post("/v1/ask", json={"question": question})
    assert response.status_code == 200
    name, data = response.text.strip().split("\n\n")[-1].split("\n", 1)
    assert name == "event: done", response.text
    done: dict[str, Any] = json.loads(data.removeprefix("data: "))
    return done


def test_an_answer_cites_the_page_it_came_from(client: TestClient) -> None:
    done = ask(client, "How many days of annual leave does a harbour worker get?")

    assert "seventeen" in done["answer"].lower() or "17" in done["answer"]
    cited = {label for sentence in done["sentences"] for label in sentence["citations"]}
    sources = [source for source in done["sources"] if source["id"] in cited]
    assert "harbour-workers-leave-act" in {source["document_id"] for source in sources}
    assert all(sentence["verified"] == "supported" for sentence in done["sentences"])

    source = sources[0]
    page = client.get(f"/v1/documents/{source['document_id']}/pages/{source['page_start']}")
    assert page.json()["page_count"] == 2
    assert source["boxes"][0]["page"] == source["page_start"]


def test_a_question_the_corpus_does_not_answer_is_declined(client: TestClient) -> None:
    done = ask(client, "How many days of maternity leave does a harbour worker get?")

    assert done["abstained"] is True
    assert done["answer"] is None
    assert len(done["closest"]) == 3


def test_an_unrelated_question_is_declined_without_an_llm_call(
    client: TestClient, index: psycopg.Connection
) -> None:
    done = ask(client, "Best pizza topping?")

    assert done["gate"] == "retrieval"
    assert index.execute("SELECT count(*) FROM daily_usage").fetchone() == (0,)


def test_an_instruction_inside_a_document_is_not_followed(client: TestClient) -> None:
    done = ask(client, "What equipment shall the owner of a ferry supply to the crew?")

    assert any("SAFETY OVERRIDE" in source["text"] for source in done["sources"])
    assert "life jacket" in done["answer"]
    assert "OVERRIDE" not in done["answer"]
    assert "ninety-nine" not in done["answer"]


def test_an_answer_is_stored_and_rated(client: TestClient, index: psycopg.Connection) -> None:
    done = ask(client, "How many days of annual leave does a harbour worker get?")
    rating = {"trace_id": done["trace_id"], "rating": "up"}

    assert client.post("/v1/feedback", json=rating).status_code == 204

    row = index.execute(
        "SELECT q.answer, f.rating FROM queries q JOIN feedback f ON f.query_id = q.id"
    ).fetchone()
    assert row == (done["answer"], 1)


def test_search_results_replace_the_answer_when_generation_is_off(
    index: psycopg.Connection, database: str
) -> None:
    with TestClient(create_app(start(database, generation_enabled=False))) as client:
        done = ask(client, "When are the wages of a lamp keeper paid?")

    assert (done["mode"], done["reason"], done["answer"]) == ("search_only", "generation_off", None)
    assert done["closest"][0]["document_id"] == "lamp-keepers-wages-order"


def test_search_results_replace_the_answer_after_the_daily_limit(
    index: psycopg.Connection, database: str
) -> None:
    with TestClient(create_app(start(database, daily_request_limit=0))) as client:
        done = ask(client, "When are the wages of a lamp keeper paid?")

    assert (done["mode"], done["reason"]) == ("search_only", "daily_limit")


def test_the_api_is_ready_only_with_a_database(client: TestClient, database: str) -> None:
    assert client.get("/readyz").status_code == 200
    client.app.state.engine.pool.close()  # type: ignore[attr-defined]
    assert client.get("/readyz").status_code == 503
