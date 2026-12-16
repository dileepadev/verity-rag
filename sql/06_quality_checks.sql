-- Checks on the chunks. Each query should return no rows, or rows worth a look.

-- 1. Short chunks: usually the end of a document; many would mean a chunking problem.
SELECT d.source_id, c.page_start, c.token_count, c.content
FROM chunks c JOIN documents d ON d.id = c.document_id
WHERE c.token_count < 50
ORDER BY c.token_count;

-- 2. Chunks without an embedding, or longer than the configured 512 tokens.
SELECT d.source_id, c.page_start, c.token_count, c.embedding IS NULL AS no_embedding
FROM chunks c JOIN documents d ON d.id = c.document_id
WHERE c.embedding IS NULL OR c.token_count > 512;

-- 3. Pages that no chunk covers (each document's pages 1..page_count).
SELECT d.source_id, page.no AS page
FROM documents d
CROSS JOIN LATERAL generate_series(1, d.page_count) AS page(no)
WHERE NOT EXISTS (
  SELECT 1 FROM chunks c
  WHERE c.document_id = d.id AND page.no BETWEEN c.page_start AND c.page_end
)
ORDER BY d.source_id, page.no;

-- 4. The same text stored twice (identical content hash).
SELECT content_sha256, count(*) AS copies, min(left(content, 120)) AS excerpt
FROM chunks
GROUP BY content_sha256
HAVING count(*) > 1
ORDER BY copies DESC;

-- 5. Token counts in buckets of 64.
SELECT (token_count / 64) * 64 AS from_tokens, count(*) AS chunks
FROM chunks
GROUP BY 1
ORDER BY 1;
