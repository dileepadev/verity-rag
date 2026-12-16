"""Documents and chunks, with the vector and full-text indexes (docs/design.md §9).

`queries` and `feedback` come with the API (#25); database roles with the deployment (#28).

Revision ID: 0001
Revises:
Create Date: 2026-12-16
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        """
        CREATE TABLE documents (
          id              UUID PRIMARY KEY,
          source_id       TEXT NOT NULL UNIQUE,         -- from sources.yaml
          title           TEXT NOT NULL,
          publisher       TEXT,
          language        TEXT NOT NULL DEFAULT 'en',
          version_label   TEXT,
          effective_date  DATE,
          superseded_by   UUID REFERENCES documents(id),
          url             TEXT,
          sha256          CHAR(64) NOT NULL UNIQUE,
          page_count      INT,
          license         TEXT,
          ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE chunks (
          id               UUID PRIMARY KEY,
          document_id      UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          section_path     TEXT,
          page_start       INT NOT NULL,
          page_end         INT NOT NULL,
          bboxes           JSONB,                      -- [{page, x0, y0, x1, y1}]
          content_type     TEXT NOT NULL CHECK (content_type IN ('text', 'table')),
          content          TEXT NOT NULL,
          context_header   TEXT,
          token_count      INT NOT NULL,
          embedding        vector(1024),               -- bge-m3 (configs/default.yaml)
          tsv              tsvector GENERATED ALWAYS AS
                           (to_tsvector('english', coalesce(context_header, '') || ' ' || content))
                           STORED,                     -- English corpus (§8.4)
          content_sha256   CHAR(64) NOT NULL,
          embedding_model  TEXT NOT NULL,
          chunker_version  TEXT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute("CREATE INDEX chunks_tsv_gin ON chunks USING gin (tsv)")
    op.execute("CREATE INDEX chunks_document ON chunks (document_id)")


def downgrade() -> None:
    op.execute("DROP TABLE chunks")
    op.execute("DROP TABLE documents")
