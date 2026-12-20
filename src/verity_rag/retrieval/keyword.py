"""Keyword retrieval: full-text matches on the chunks' `tsv` column (design §8.5 step 3).

The question's words, stemmed by Postgres's `english` configuration with its stop
words dropped, are ORed and the matches ranked by `ts_rank_cd`, which rewards
chunks where the words occur often and close together. ORing keeps a question from
matching nothing, as `websearch_to_tsquery` (every word required) mostly would.
Section numbers and exact terms ("gratuity", "12") stay words of their own. `tsv`
covers the contextual header too (E2). Superseded documents and other index
versions are left out, as in dense search.
"""

import psycopg

from verity_rag.retrieval.dense import RetrievedChunk


def keyword_search(
    connection: psycopg.Connection, question: str, top_k: int, index_version: str
) -> list[RetrievedChunk]:
    """The `top_k` best full-text matches of `index_version`; ties in id order."""
    rows = connection.execute(
        """
        WITH q AS (
          -- the stemmed words are already lexemes: 'simple' keeps them as they are
          SELECT to_tsquery('simple', string_agg(quote_literal(lexeme), ' | ')) AS query
          FROM unnest(to_tsvector('english', %(question)s))
        )
        SELECT c.id::text, d.source_id, d.title, c.section_path, c.page_start, c.page_end,
               c.content, NULL::float8 AS distance, c.context_header, d.effective_date
        FROM chunks c JOIN documents d ON d.id = c.document_id, q
        WHERE c.tsv @@ q.query AND d.superseded_by IS NULL
          AND c.chunker_version = %(version)s
        ORDER BY ts_rank_cd(c.tsv, q.query) DESC, c.id
        LIMIT %(top_k)s
        """,
        {"question": question, "version": index_version, "top_k": top_k},
    ).fetchall()
    return [RetrievedChunk(*row) for row in rows]
