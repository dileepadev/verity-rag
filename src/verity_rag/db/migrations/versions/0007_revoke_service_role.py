"""Keep every Supabase API role off the tables, now and by default (docs/security.md).

`service_role` is what the project's secret key signs in as. The API uses that key only for
links to page images, so it needs no table, least of all people's questions. New tables in
`public` would be granted to all three roles again, so those defaults go too. On a server
without the roles (local Postgres, CI) this does nothing.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-27
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

REVOKE = """
    DO $$
    DECLARE api_role text;
    BEGIN
      FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT FROM pg_roles WHERE rolname = api_role) THEN
          EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %I', api_role);
          EXECUTE format(
            'ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM %I', api_role
          );
        END IF;
      END LOOP;
    END
    $$
"""


def upgrade() -> None:
    op.execute(REVOKE)


def downgrade() -> None:
    # The grants were Supabase's defaults, not this project's: they are not restored.
    pass
