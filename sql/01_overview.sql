-- Overview of the local index: row counts, sizes, and how the chunks were built.
-- Run against the verity_rag database (make up, make migrate, make ingest).

SELECT
  (SELECT count(*) FROM documents)                          AS documents,
  (SELECT count(*) FROM documents WHERE superseded_by IS NOT NULL) AS superseded,
  (SELECT count(*) FROM chunks)                             AS chunks,
  (SELECT sum(token_count) FROM chunks)                     AS tokens,
  (SELECT round(avg(token_count)) FROM chunks)              AS avg_tokens_per_chunk,
  (SELECT sum(page_count) FROM documents)                   AS pages,
  pg_size_pretty(pg_database_size(current_database()))    AS database_size;

-- Which chunker and embedding model produced the rows (should be one line).
SELECT chunker_version, embedding_model, count(*) AS chunks
FROM chunks
GROUP BY chunker_version, embedding_model
ORDER BY chunks DESC;
