-- The chunks of one document in page order. Change the source_id below
-- (see sql/02_documents.sql for the list).

WITH params AS (
  SELECT 'employees-provident-fund-act'::text AS source_id
)
SELECT
  c.page_start,
  c.page_end,
  c.section_path,
  c.token_count,
  c.content
FROM chunks c
JOIN documents d ON d.id = c.document_id
JOIN params p    ON p.source_id = d.source_id
ORDER BY c.page_start, c.page_end, c.id;
