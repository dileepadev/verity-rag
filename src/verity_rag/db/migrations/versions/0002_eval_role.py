"""The read-only role the CI eval gate uses on the hosted index (docs/design.md §9, §12.5).

`verity_rag_eval` can only read `documents` and `chunks`. It is created without a
login; the password is set on the hosted database only, outside the code:
`ALTER ROLE verity_rag_eval WITH LOGIN PASSWORD '...'`. The API and ingestion roles
come with the deployment (#28).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-19
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Roles belong to the whole server, so another database may have created it already.
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'verity_rag_eval') THEN
            CREATE ROLE verity_rag_eval NOLOGIN;
          END IF;
        END
        $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO verity_rag_eval")
    op.execute("GRANT SELECT ON documents, chunks TO verity_rag_eval")


def downgrade() -> None:
    # The role stays: other databases on the same server may still use it.
    op.execute("REVOKE SELECT ON documents, chunks FROM verity_rag_eval")
    op.execute("REVOKE USAGE ON SCHEMA public FROM verity_rag_eval")
