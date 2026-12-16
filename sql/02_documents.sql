-- Every document with its pages, chunks and tokens, largest first.

SELECT
  d.source_id,
  d.title,
  d.page_count,
  count(c.id)                     AS chunks,
  coalesce(sum(c.token_count), 0) AS tokens,
  s.source_id                     AS superseded_by,
  d.ingested_at
FROM documents d
LEFT JOIN chunks c    ON c.document_id = d.id
LEFT JOIN documents s ON s.id = d.superseded_by
GROUP BY d.id, s.source_id
ORDER BY chunks DESC;
