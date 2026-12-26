"""The eval runner end to end: real Postgres search, a fake LLM, then the report."""

from collections.abc import Sequence
from pathlib import Path

import psycopg
import pytest
from openai.types.chat import ChatCompletionMessageParam

from integration.fakes import LetterEmbedder
from verity_rag.config import DEFAULT_CONFIG_PATH, ChunkingConfig, load_settings
from verity_rag.evals.golden import Evidence, GoldenRecord
from verity_rag.evals.report import render
from verity_rag.evals.run import build_meta, load_meta, load_results, run_eval
from verity_rag.ingest.fetch import Source
from verity_rag.ingest.index import index_document
from verity_rag.llm import Completion, Usage
from verity_rag.retrieval.dense import dense_search
from verity_rag.retrieval.find import Found

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
CHUNKING = ChunkingConfig(max_tokens=200, overlap_tokens=0, chunker_version="test-v1")
LEAVE = "an employee is entitled to fourteen days of annual leave"


class FakeClient:
    def __init__(self) -> None:
        self.roles: list[str] = []

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        self.roles.append(role)
        if role == "judge":
            return Completion(role, "judge", '{"correct": "yes"}', "stop", Usage(80, 9), False)
        prompt = str(messages[0]["content"])
        text = "Fourteen days [S1]." if "leave" in prompt.split("## Question")[1] else "NO_ANSWER"
        return Completion(role, "gen", text, "stop", Usage(700, 30), False)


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


def test_eval_run_and_report(connection: psycopg.Connection, tmp_path: Path) -> None:
    add(connection, "shop-act", 4, LEAVE)
    add(connection, "wages-act", 2, "wages are paid monthly by the employer")
    records = [
        GoldenRecord(
            id="q001",
            question="How many days of annual leave?",
            category="factoid",
            answerable=True,
            gold_answer="Fourteen days.",
            evidence=[Evidence(document="shop-act", page=4, quote="fourteen days of annual leave")],
            difficulty="easy",
            source="human",
            split="dev",
            dataset_version="v0",
        ),
        GoldenRecord(
            id="q002",
            question="What is the pension for astronauts?",
            category="unanswerable",
            answerable=False,
            difficulty="easy",
            source="human",
            split="dev",
            dataset_version="v0",
        ),
    ]
    base = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)
    run_config = base.evals.run.model_copy(update={"out_dir": tmp_path / "out"})
    settings = base.model_copy(update={"evals": base.evals.model_copy(update={"run": run_config})})
    dataset = tmp_path / "golden.jsonl"
    dataset.write_text("x\n", encoding="utf-8")
    meta = build_meta(settings, REPO_ROOT, "E0", "dev", dataset, records, ("a1b2c3d", False))
    embedder = LetterEmbedder()

    def retrieve(question: str, depth: int) -> Found:
        return Found(dense_search(connection, embedder, question, depth, CHUNKING.index_version))

    client = FakeClient()
    run_dir = run_eval(records, settings, REPO_ROOT, meta, retrieve, client)

    leave, astronauts = load_results(run_dir)
    assert len(leave.retrieved) == 2
    assert any(chunk.hits == [0] for chunk in leave.retrieved)
    assert leave.verdict == "yes"
    assert (astronauts.abstained, astronauts.verdict) == (True, "yes")
    assert client.roles == ["generator", "judge", "generator"]

    report = render(load_meta(run_dir), load_results(run_dir), settings.evals.run)
    assert "| Recall@10 | 1.000 |" in report
    assert "| Abstention recall | 1.000 |" in report
