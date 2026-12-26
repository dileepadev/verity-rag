"""One question in, its passages out, with the configured mode (docs/design.md §8.12):
the fixed pipeline's retrieval (`search.py`), or a model searching in steps (`agent.py`),
for every question or only for those the router picks (`route.py`)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import psycopg

from verity_rag.config import Settings
from verity_rag.ingest.embed import Embedder
from verity_rag.retrieval.agent import Search, ToolClient, gather
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.rerank import Reranker, rerank
from verity_rag.retrieval.rewrite import Rewriter
from verity_rag.retrieval.route import asks_several_things
from verity_rag.retrieval.search import retrieve
from verity_rag.retrieval.sections import Section, list_sections, read_section
from verity_rag.retrieval.tools import Toolbox
from verity_rag.tracing import stage


@dataclass(frozen=True, slots=True)
class Found:
    """The passages, best first, and how the agent found them, if it did."""

    chunks: list[RetrievedChunk]
    search: Search | None = None


@dataclass(frozen=True, slots=True)
class IndexSections:
    """The sections of one index version."""

    connection: psycopg.Connection
    index_version: str

    def outline(self, document: str) -> list[Section]:
        return list_sections(self.connection, document, self.index_version)

    def read(self, document: str, section_path: str) -> list[RetrievedChunk]:
        return read_section(self.connection, document, section_path, self.index_version)


@dataclass(frozen=True, slots=True)
class Finder:
    """Finds passages with the models and the connection it was given."""

    connection: psycopg.Connection
    embedder: Embedder
    settings: Settings
    count_tokens: Callable[[str], int] = len  # agentic retrieval only, like `client`
    reranker: Reranker | None = None
    rewriter: Rewriter | None = None
    client: ToolClient | None = None
    root: Path = Path()

    def find(self, question: str, top_k: int) -> Found:
        """The `top_k` passages for the question."""
        agent = self.settings.agent
        if agent.enabled and (agent.route == "all" or asks_several_things(question)):
            return self._agentic(question, top_k)
        return Found(self._fixed(question, top_k, self.rewriter))

    def _fixed(
        self, question: str, top_k: int, rewriter: Rewriter | None = None
    ) -> list[RetrievedChunk]:
        return retrieve(
            self.connection,
            self.embedder,
            question,
            top_k,
            self.settings,
            self.reranker,
            rewriter,
        )

    def _agentic(self, question: str, top_k: int) -> Found:
        """The passages the model chose, then the others it saw, each group in the
        reranker's order for the question itself. Gate 1 reads those scores, so it works
        as in the fixed pipeline. None if the model found that nothing answers it."""
        if self.client is None:
            raise ValueError("agentic retrieval needs an LLM client")
        config = self.settings.agent
        toolbox = Toolbox(
            search=lambda query: self._fixed(query, config.search_results),
            sections=IndexSections(self.connection, self.settings.chunking.index_version),
            config=config,
            count_tokens=self.count_tokens,
        )
        with stage("agent", "agent"):
            search = gather(self.client, config, question, toolbox, self.root)
        if search.declined:
            return Found([], search)
        ranked = [*self._ranked(question, search.chosen), *self._ranked(question, search.others)]
        return Found(ranked[:top_k], search)

    def _ranked(self, question: str, chunks: Sequence[RetrievedChunk]) -> list[RetrievedChunk]:
        if self.reranker is None:
            return [replace(chunk, rerank_score=None) for chunk in chunks]
        with stage("rerank", passages=len(chunks)):
            return rerank(self.reranker, question, chunks, len(chunks))
