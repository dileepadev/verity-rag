"""The API for the web app's Playwright test: the real app and answering code, with fixed
passages from the fixture corpus and scripted LLM replies. No database, models or key.

    uv run python tests/e2e_server.py    # port 8010
"""

import json
import sys
from collections.abc import Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx2
import openai
import uvicorn
from openai.types.chat import ChatCompletionMessageParam

sys.path.insert(0, str(Path(__file__).parent / "unit"))

from api.fakes import FakeEngine, engine

from verity_rag.api.app import create_app
from verity_rag.api.engine import Found, _source
from verity_rag.api.schemas import PageOut, SourceOut
from verity_rag.llm import Completion, Usage
from verity_rag.pages import LocalPages
from verity_rag.retrieval.dense import RetrievedChunk

CORPUS = Path(__file__).parent / "fixtures" / "corpus"
ACT = "harbour-workers-leave-act"
ANSWERS = {
    "annual": "A harbour worker gets seventeen days of annual leave with full pay [S1].",
    "sick": "A harbour worker gets nine days of sick leave [S1].",
}


class Script:
    """Answers questions about annual leave, can't check answers about sick leave, and
    declines the rest."""

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        if ANSWERS["sick"].removesuffix(" [S1].") in str(messages):
            raise openai.APIConnectionError(request=httpx2.Request("POST", "https://llm.example"))
        return Completion(role, "fake", '{"P1": "supported"}', "stop", Usage(100, 10), False)

    def stream(
        self, role: str, messages: Sequence[ChatCompletionMessageParam]
    ) -> Iterator[str | Completion]:
        question = str(messages[-1].get("content")).rsplit("Question", 1)[-1]
        text = next((a for topic, a in ANSWERS.items() if topic in question), "NO_ANSWER")
        for word in text.split(" "):
            yield f"{word} "
        yield Completion(role, "fake", text, "stop", Usage(1000, 50), False)


class FixtureEngine(FakeEngine):
    """Passages with the boxes that Docling found in the fixture PDF."""

    boxes: dict[str, object]

    def sources(self, chunks: Sequence[RetrievedChunk]) -> list[SourceOut]:
        url = "https://example.org/act.pdf"
        details: dict[str, tuple[Any, str | None]] = {
            part: (boxes, url) for part, boxes in self.boxes.items()
        }
        return [_source(position, c, details) for position, c in enumerate(chunks, start=1)]

    def page(self, document_id: str, page: int, base_url: str) -> PageOut | None:
        url = LocalPages(CORPUS / "pages", "webp").link(document_id, page, base_url)
        return PageOut(url=url, scale=1.5, page=page, page_count=2) if url else None


def build() -> FixtureEngine:
    base = engine(api={"allowed_origins": ["http://localhost:3010"], "rate_limit_ip": "100/minute"})
    settings = base.settings
    ingest = settings.ingest.model_copy(update={"data_dir": CORPUS})
    built = FixtureEngine(
        settings=settings.model_copy(update={"ingest": ingest}),
        pool=base.pool,
        embedder=base.embedder,
        client=Script(),
        count_tokens=base.count_tokens,
        root=base.root,
    )
    built.is_ready, built.answers_left, built.recorded, built.rated = True, 100, [], []
    built.boxes, chunks = {}, []
    parsed = json.loads((CORPUS / "parsed" / ACT / "normalized.json").read_text(encoding="utf-8"))
    items = [item for item in parsed["items"] if item["type"] != "section_header"]
    template = base.found.chunks[0]
    for number, item in enumerate(items, start=1):
        [place] = item["provenance"]
        x0, y0, x1, y1 = place["bbox"]
        box = {"page": place["page_no"], "x0": x0, "y0": y0, "x1": x1, "y1": y1}
        built.boxes[f"id{number}"] = [box]
        chunks.append(
            replace(
                template,
                chunk_id=f"id{number}",
                source_id=ACT,
                title="Harbour Workers (Leave) Act",
                section_path=item["section_path"][-1],
                page_start=place["page_no"],
                page_end=place["page_no"],
                content=item["text"],
            )
        )
    built.found = Found(chunks)
    return built


if __name__ == "__main__":
    uvicorn.run(create_app(build()), port=8010, log_level="warning")
