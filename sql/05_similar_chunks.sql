-- The chunks nearest to one chunk by embedding (cosine distance), as dense
-- retrieval sees them. Pick a document and page below; the first chunk that
-- starts on that page is the reference.

WITH params AS (
  SELECT 'employees-provident-fund-act'::text AS source_id, 12 AS page
),
reference AS (
  SELECT c.id, c.embedding
  FROM chunks c
  JOIN documents d ON d.id = c.document_id
  JOIN params p    ON p.source_id = d.source_id AND c.page_start = p.page
  ORDER BY c.id
  LIMIT 1
)
SELECT
  d.source_id,
  c.page_start,
  c.page_end,
  round((c.embedding <=> r.embedding)::numeric, 4) AS distance,
  left(c.content, 200) AS excerpt
FROM chunks c
JOIN documents d ON d.id = c.document_id
CROSS JOIN reference r
ORDER BY c.embedding <=> r.embedding
LIMIT 10;
