"""Keep Supabase's API roles off the index tables (docs/design.md §9, runbook).

Supabase grants `anon` and `authenticated` every privilege on new tables in `public`,
so with the project's Data API on, anyone holding the public key could read or change
the index. Verity RAG connects through Postgres only. This revokes those grants; on a
server without the roles (local Postgres, CI) it does nothing.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

_TABLES = "documents, chunks, alembic_version"


def upgrade() -> None:
    op.execute(
        f"""
        DO $$
        DECLARE api_role text;
        BEGIN
          FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated'] LOOP
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = api_role) THEN
              EXECUTE format('REVOKE ALL ON {_TABLES} FROM %I', api_role);
            END IF;
          END LOOP;
        END
        $$
        """
    )


def downgrade() -> None:
    # The grants were Supabase's defaults, not this project's: they are not restored.
    pass
