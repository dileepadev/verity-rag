"""A document's sections, as the index stores them: the outline, and one section's text.
Agentic retrieval reads them (docs/design.md §8.12)."""

from dataclasses import dataclass

import psycopg

from verity_rag.retrieval.dense import RetrievedChunk


@dataclass(frozen=True, slots=True)
class Section:
    """One line of a document's outline."""

    path: str
    page_start: int
    page_end: int


def list_sections(
    connection: psycopg.Connection, source_id: str, index_version: str
) -> list[Section]:
    """The document's sections in page order; none if it is unknown or superseded."""
    rows = connection.execute(
        """
        SELECT c.section_path, min(c.page_start), max(c.page_end)
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE d.source_id = %s AND d.superseded_by IS NULL
          AND c.chunker_version = %s AND c.section_path IS NOT NULL
        GROUP BY c.section_path
        ORDER BY min(c.page_start), max(c.page_end), c.section_path
        """,
        (source_id, index_version),
    ).fetchall()
    return [Section(*row) for row in rows]


def read_section(
    connection: psycopg.Connection, source_id: str, section_path: str, index_version: str
) -> list[RetrievedChunk]:
    """The section's chunks in page order; none if there is no such section."""
    rows = connection.execute(
        """
        SELECT c.id::text, d.source_id, d.title, c.section_path, c.page_start, c.page_end,
               c.content, NULL::float8, c.context_header, d.effective_date
        FROM chunks c JOIN documents d ON d.id = c.document_id
        WHERE d.source_id = %s AND d.superseded_by IS NULL
          AND c.chunker_version = %s AND c.section_path = %s
        ORDER BY c.page_start, c.page_end, c.id
        """,
        (source_id, index_version, section_path),
    ).fetchall()
    return [RetrievedChunk(*row) for row in rows]
