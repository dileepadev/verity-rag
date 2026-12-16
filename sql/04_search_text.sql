-- Find chunks by their words. Change the search word in both queries below.
-- E0 retrieval is dense only; this shows what a keyword search would find (E3).

WITH params AS (
  SELECT 'gratuity'::text AS words
)
-- 1. Plain substring match, case-insensitive.
SELECT d.source_id, c.page_start, c.page_end, c.section_path, left(c.content, 300) AS excerpt
FROM chunks c
JOIN documents d ON d.id = c.document_id
JOIN params p    ON c.content ILIKE '%' || p.words || '%'
ORDER BY d.source_id, c.page_start
LIMIT 50;

-- 2. Full-text search on the generated tsv column, ranked (design §8.5 step 3).
WITH params AS (
  SELECT websearch_to_tsquery('english', 'gratuity') AS query
)
SELECT
  d.source_id,
  c.page_start,
  c.page_end,
  round(ts_rank_cd(c.tsv, p.query)::numeric, 4) AS rank,
  left(c.content, 300) AS excerpt
FROM chunks c
JOIN documents d ON d.id = c.document_id
JOIN params p    ON c.tsv @@ p.query
ORDER BY rank DESC
LIMIT 20;
