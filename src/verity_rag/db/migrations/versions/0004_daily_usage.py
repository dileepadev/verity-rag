"""How many answers were generated each day, for the daily limit (docs/design.md §8.8).

It is a table because the API scales to zero: a counter in memory would start again
with every new instance. It holds counts only, nothing about users.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-24
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE daily_usage (
          day      DATE PRIMARY KEY,   -- UTC
          answers  INT NOT NULL CHECK (answers >= 0)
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
              EXECUTE format('REVOKE ALL ON daily_usage FROM %I', api_role);
            END IF;
          END LOOP;
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE daily_usage")
