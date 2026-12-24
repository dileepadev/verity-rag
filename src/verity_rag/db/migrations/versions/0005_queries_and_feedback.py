"""Answered questions and their ratings (docs/design.md §9, §15.1).

`queries` holds the question and the answer after redaction, never the original text.
Both tables are kept for 30 days (§15.2).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE queries (
          id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
          trace_id           TEXT NOT NULL UNIQUE,
          question_redacted  TEXT NOT NULL,
          mode               TEXT NOT NULL CHECK (mode IN ('answer', 'search_only')),
          reason             TEXT,                -- why it was search-only
          answer             TEXT,                -- redacted; NULL when declined
          abstained          BOOLEAN NOT NULL,
          abstain_gate       TEXT CHECK (abstain_gate IN ('retrieval', 'model', 'verifier')),
          model              TEXT NOT NULL,
          input_tokens       INT,
          output_tokens      INT,
          latency_ms         INT NOT NULL,
          ttft_ms            INT,
          config_hash        TEXT NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX queries_created_at ON queries (created_at)")
    op.execute(
        """
        CREATE TABLE feedback (
          query_id    UUID PRIMARY KEY REFERENCES queries(id) ON DELETE CASCADE,
          rating      SMALLINT NOT NULL CHECK (rating IN (-1, 1)),
          reason      TEXT CHECK (reason IN ('wrong', 'missing_citation',
                        'should_have_answered', 'should_have_refused', 'other')),
          comment     TEXT,                       -- redacted
          created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    # Supabase grants its API roles every privilege on new tables; see 0003.
    op.execute(
        """
        DO $$
        DECLARE api_role text;
        BEGIN
          FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated'] LOOP
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = api_role) THEN
              EXECUTE format('REVOKE ALL ON queries, feedback FROM %I', api_role);
            END IF;
          END LOOP;
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE feedback, queries")
