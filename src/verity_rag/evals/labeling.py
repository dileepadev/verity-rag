"""Helpers for labelling the golden set by hand: page text, and pages that may hold an answer.

The maintainer reads the page and picks the quote; nothing here writes a label.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg

from verity_rag.ingest.embed import Embedder
from verity_rag.ingest.layout import clean_layout
from verity_rag.retrieval.dense import RetrievedChunk, dense_search


@dataclass(frozen=True, slots=True)
class Page:
    """One PDF page of a parsed document."""

    document: str
    page: int
    text: str
    image: Path | None


class ParsedCorpus:
    """Reads `data/parsed/[document]/normalized.json` files, each once."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self._documents: dict[str, dict[str, Any] | None] = {}

    def page(self, document: str, page: int, clean: bool = False) -> Page | None:
        """The page's items in reading order, one per line; None if there is no such page.
        With `clean`, the items after the layout cleanup (#69), each margin note on a
        `[margin]` line before the item it was attached to."""
        normalized = self._load(document)
        if normalized is None or not 1 <= page <= normalized["page_count"]:
            return None
        items = normalized["items"]
        if clean:
            widths = {entry["page_no"]: entry["width"] for entry in normalized["pages"]}
            items = clean_layout(items, widths)
        texts = [
            "\n".join(
                [*(f"[margin] {note}" for note in item.get("margin_notes", [])), item["text"]]
            )
            for item in items
            if any(provenance["page_no"] == page for provenance in item["provenance"])
        ]
        image = next(
            (entry["image"] for entry in normalized["pages"] if entry["page_no"] == page), None
        )
        return Page(document, page, "\n".join(texts), self.data_dir / image if image else None)

    def search(self, phrase: str, context: int = 80) -> list[tuple[str, int, str]]:
        """Every (document, page, excerpt) whose text contains the phrase, ignoring case
        and spacing; documents in name order, pages in order."""
        needle = " ".join(phrase.lower().split())
        hits = []
        for folder in sorted((self.data_dir / "parsed").glob("*/normalized.json")):
            document = folder.parent.name
            normalized = self._load(document)
            if normalized is None or not needle:
                continue
            for page_no in range(1, normalized["page_count"] + 1):
                found = self.page(document, page_no)
                text = " ".join(found.text.split()) if found else ""
                position = text.lower().find(needle)
                if position >= 0:
                    start = max(0, position - context)
                    hits.append((document, page_no, text[start : position + len(needle) + context]))
        return hits

    def page_text(self, document: str, page: int) -> str | None:
        """For `golden.check`: the page's text, or None."""
        found = self.page(document, page)
        return found.text if found else None

    def _load(self, document: str) -> dict[str, Any] | None:
        if document not in self._documents:
            path = self.data_dir / "parsed" / document / "normalized.json"
            self._documents[document] = (
                json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
            )
        return self._documents[document]


@dataclass(frozen=True, slots=True)
class Candidate:
    """A page range that may answer a question, and how it was found."""

    method: str  # "keyword" or "dense"
    document: str
    page_start: int
    page_end: int
    score: float
    excerpt: str


def keyword_candidates(
    connection: psycopg.Connection, question: str, limit: int, index_version: str
) -> list[Candidate]:
    """Full-text matches on the chunks' `tsv` column, best first (OR of the question's words)."""
    rows = connection.execute(
        """
        WITH q AS (
          -- the question's stemmed words, ORed; 'simple' keeps them as they are
          SELECT to_tsquery('simple', string_agg(quote_literal(lexeme), ' | ')) AS query
          FROM unnest(to_tsvector('english', %(question)s))
        )
        SELECT d.source_id, c.page_start, c.page_end, ts_rank_cd(c.tsv, q.query), c.content
        FROM chunks c JOIN documents d ON d.id = c.document_id, q
        WHERE c.tsv @@ q.query AND d.superseded_by IS NULL
          AND c.chunker_version = %(version)s
        ORDER BY 4 DESC
        LIMIT %(limit)s
        """,
        {"question": question, "limit": limit, "version": index_version},
    ).fetchall()
    return [Candidate("keyword", row[0], row[1], row[2], float(row[3]), row[4]) for row in rows]


def chunks_by_id(
    connection: psycopg.Connection, chunk_ids: Sequence[str]
) -> dict[str, RetrievedChunk]:
    """The stored chunks with these ids, with their document's id and title."""
    rows = connection.execute(
        """
        SELECT c.id::text, d.source_id, d.title, c.section_path, c.page_start, c.page_end,
               c.content, NULL::float8, c.context_header, d.effective_date
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE c.id::text = ANY(%(ids)s)
        """,
        {"ids": list(chunk_ids)},
    ).fetchall()
    return {row[0]: RetrievedChunk(*row) for row in rows}


def dense_candidates(
    connection: psycopg.Connection,
    embedder: Embedder,
    question: str,
    limit: int,
    index_version: str,
) -> list[Candidate]:
    """The nearest chunks, as `make ask` would retrieve them; score is 1 - cosine distance."""
    return [
        Candidate(
            "dense",
            chunk.source_id,
            chunk.page_start,
            chunk.page_end,
            1 - (chunk.distance or 0.0),  # dense search always sets it
            chunk.content,
        )
        for chunk in dense_search(connection, embedder, question, limit, index_version)
    ]
