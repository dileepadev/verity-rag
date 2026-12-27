import json
from pathlib import Path
from typing import Any

import httpx2
import openai
import psycopg
import pytest

from api.fakes import FakeEngine, chunk, engine
from verity_rag.api.answer import sentence_checks
from verity_rag.api.engine import Found, load_engine, serving_settings
from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.generation.citations import CitationPair
from verity_rag.verification.verifier import Verification

REPO_ROOT = Path(__file__).resolve().parents[3]
SUPPORTED = '{"P1": "supported"}'
QUESTION = {"question": "How many days of leave?"}


def events(response: Any) -> list[tuple[str, dict[str, Any]]]:
    found = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        found.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return found


def ask(serve: Any, built: FakeEngine) -> list[tuple[str, dict[str, Any]]]:
    response = serve(built).post("/v1/ask", json=QUESTION)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return events(response)


def test_ask_streams_sources_text_checks_and_the_final_answer(serve: Any) -> None:
    found = ask(serve, engine("You get ten days [S1].", SUPPORTED))

    names = [name for name, _ in found]
    assert names[0] == "meta"
    assert names[-2:] == ["verification", "done"]
    assert "".join(data["text"] for name, data in found if name == "token") == (
        "You get ten days [S1]."
    )
    meta, done = found[0][1], found[-1][1]
    assert meta["mode"] == "answer"
    assert meta["sources"][0]["id"] == "S1"
    assert meta["sources"][0]["boxes"] == [{"page": 1, "x0": 1.0, "y0": 2.0, "x1": 3.0, "y1": 4.0}]
    assert done["trace_id"] == meta["trace_id"]
    assert done["answer"] == "You get ten days [S1]."
    assert done["sentences"] == [
        {"text": "You get ten days", "citations": ["S1"], "verified": "supported"}
    ]
    assert done["usage"] == {"input_tokens": 1100, "output_tokens": 60}
    assert done["ttft_ms"] <= done["latency_ms"]
    assert done["models"]["generator"] == done["models"]["verifier"] == "fake"
    assert done["models"]["embedding"]


def test_the_no_answer_marker_is_never_streamed(serve: Any) -> None:
    found = ask(serve, engine("NO_ANSWER"))

    assert [name for name, _ in found] == ["meta", "done"]
    done = found[-1][1]
    assert done["abstained"] is True
    assert done["gate"] == "model"
    assert done["answer"] is None
    assert len(done["closest"]) == 3


def test_text_that_only_starts_like_the_marker_is_streamed_whole(serve: Any) -> None:
    found = ask(serve, engine("NO_ONE may be dismissed [S1].", SUPPORTED))

    assert "".join(data["text"] for name, data in found if name == "token") == (
        "NO_ONE may be dismissed [S1]."
    )


def test_weak_passages_are_declined_without_an_llm_call(serve: Any) -> None:
    built = engine()
    built.found = Found([chunk(1, 0.001), chunk(2, 0.001)])

    found = ask(serve, built)

    assert found[-1][1]["gate"] == "retrieval"
    assert built.client.roles == []  # type: ignore[attr-defined]


def test_an_answer_the_verifier_rejects_is_withdrawn(serve: Any) -> None:
    done = ask(serve, engine("Ninety days [S1].", '{"P1": "unsupported"}'))[-1][1]

    assert done["abstained"] is True
    assert done["gate"] == "verifier"
    assert done["answer"] is None
    assert done["sentences"] == []


def test_gate_1_is_off_when_reranking_was_skipped(serve: Any) -> None:
    built = engine("Ten days [S1].", SUPPORTED)
    built.found = Found([chunk(1, None), chunk(2, None)], ["rerank"])

    found = ask(serve, built)

    assert found[0][1]["degraded"] == ["rerank"]
    assert found[-1][1]["answer"] == "Ten days [S1]."


def test_generation_off_returns_the_passages(serve: Any) -> None:
    built = engine(api={"generation_enabled": False})

    found = ask(serve, built)

    assert [name for name, _ in found] == ["meta", "done"]
    done = found[-1][1]
    assert (done["mode"], done["reason"]) == ("search_only", "generation_off")
    assert len(done["sources"]) == 4
    assert built.client.roles == []  # type: ignore[attr-defined]


def provider_down() -> openai.APIConnectionError:
    return openai.APIConnectionError(request=httpx2.Request("POST", "https://llm.example"))


def test_an_unavailable_llm_falls_back_to_the_passages(serve: Any) -> None:
    found = ask(serve, engine(provider_down()))

    assert [name for name, _ in found] == ["meta", "meta", "done"]
    assert found[-1][1]["reason"] == "llm_unavailable"


def test_an_unavailable_verifier_withdraws_the_answer_for_the_passages(serve: Any) -> None:
    found = ask(serve, engine("Ten days [S1].", provider_down()))

    names = [name for name, _ in found]
    assert names[0] == "meta"
    assert "token" in names
    assert names[-2:] == ["meta", "done"]
    done = found[-1][1]
    assert (done["mode"], done["reason"]) == ("search_only", "llm_unavailable")
    assert done["answer"] is None
    assert len(done["sources"]) == 4


def test_a_slow_answer_ends_with_a_timeout(serve: Any) -> None:
    found = ask(serve, engine("Ten days [S1].", api={"request_timeout_s": 1e-9}))

    assert found[-1] == (
        "error",
        {"code": "timeout", "message": "The answer took too long. Try again."},
    )


@pytest.mark.parametrize("question", ["", "   ", "x" * 1001])
def test_empty_and_long_questions_are_rejected(serve: Any, question: str) -> None:
    client = serve(engine())

    assert client.post("/v1/ask", json={"question": question}).status_code == 422
    assert client.post("/v1/search", json={"question": question}).status_code == 422


def test_search_returns_passages(serve: Any) -> None:
    body = serve(engine()).post("/v1/search", json=QUESTION).json()

    assert [passage["id"] for passage in body["passages"]] == ["S1", "S2", "S3", "S4"]
    assert body["passages"][0]["text"] == "Text of section 1."


def test_health_and_readiness(serve: Any) -> None:
    built = engine()
    client = serve(built)

    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").status_code == 200
    built.is_ready = False
    assert client.get("/readyz").status_code == 503


def test_a_database_error_is_a_503(serve: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def down(*_: object, **__: object) -> Found:
        raise psycopg.OperationalError("connection refused at db.internal")

    built = engine()
    monkeypatch.setattr(FakeEngine, "search", down)
    response = serve(built).post("/v1/ask", json=QUESTION)

    assert response.status_code == 503
    assert "db.internal" not in response.text


def test_a_sentence_takes_its_worst_check() -> None:
    pairs = [CitationPair("A", "S1"), CitationPair("A", "S2"), CitationPair("B", "S1")]
    checked = sentence_checks(Verification(pairs, ["supported", "partial", None], None))

    assert [(s.text, s.citations, s.verified) for s in checked] == [
        ("A", ["S1", "S2"], "partial"),
        ("B", ["S1"], "unchecked"),
    ]


def test_serving_settings_use_the_served_pipeline_without_a_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GENERATION_ENABLED", "false")

    settings = serving_settings()

    assert settings.rerank.enabled
    assert settings.abstention.enabled
    assert not settings.llm.cache.enabled
    assert settings.llm.timeout_s == settings.api.request_timeout_s
    assert not settings.api.generation_enabled


def test_the_api_refuses_agentic_retrieval() -> None:
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)
    agent = settings.agent.model_copy(update={"enabled": True})

    with pytest.raises(ValueError, match="fixed pipeline"):
        load_engine(settings.model_copy(update={"agent": agent}))
