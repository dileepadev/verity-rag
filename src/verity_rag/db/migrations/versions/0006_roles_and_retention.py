"""Least-privilege roles for the API and ingestion, and the 30-day retention job
(docs/design.md §9, §14.3, §15.2).

The roles have no password and can't log in until the owner sets one (docs/runbook.md).
`verity_rag_app` can write questions and ratings but can't read them back: only the
columns the rating lookup needs are readable.

The retention job needs pg_cron, which Supabase has. Where it is missing (local
Postgres, CI) only the function is created.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-24
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

JOB = "delete-old-queries"

GRANTS = (
    "USAGE ON SCHEMA public TO verity_rag_app, verity_rag_ingest",
    "SELECT ON documents, chunks TO verity_rag_app",
    "INSERT, SELECT (id, trace_id) ON queries TO verity_rag_app",
    "INSERT, UPDATE, SELECT ON feedback TO verity_rag_app",
    "INSERT, UPDATE, SELECT ON daily_usage TO verity_rag_app",
    "SELECT, INSERT, UPDATE, DELETE ON documents, chunks TO verity_rag_ingest",
)


def upgrade() -> None:
    # Roles belong to the whole server, so another database may have created them already.
    op.execute(
        """
        DO $$
        DECLARE new_role text;
        BEGIN
          FOREACH new_role IN ARRAY ARRAY['verity_rag_app', 'verity_rag_ingest'] LOOP
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = new_role) THEN
              EXECUTE format('CREATE ROLE %I NOLOGIN', new_role);
            END IF;
          END LOOP;
        END
        $$
        """
    )
    for grant in GRANTS:
        op.execute(f"GRANT {grant}")
    op.execute(
        """
        CREATE FUNCTION delete_old_queries() RETURNS void
        LANGUAGE sql SET search_path = '' AS
        $$ DELETE FROM public.queries WHERE created_at < now() - interval '30 days' $$
        """
    )
    op.execute("REVOKE EXECUTE ON FUNCTION delete_old_queries() FROM PUBLIC")
    op.execute(
        """
        DO $$
        DECLARE api_role text;
        BEGIN
          FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = api_role) THEN
              EXECUTE format('REVOKE EXECUTE ON FUNCTION delete_old_queries() FROM %I', api_role);
            END IF;
          END LOOP;
        END
        $$
        """
    )
    op.execute(
        f"""
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_available_extensions WHERE name = 'pg_cron') THEN
            CREATE EXTENSION IF NOT EXISTS pg_cron;
            PERFORM cron.schedule('{JOB}', '15 3 * * *', 'SELECT public.delete_old_queries()');
          ELSE
            RAISE NOTICE 'pg_cron is not available: old questions are not deleted here';
          END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
          IF EXISTS (SELECT FROM pg_extension WHERE extname = 'pg_cron') THEN
            PERFORM cron.unschedule(jobid) FROM cron.job WHERE jobname = '{JOB}';
          END IF;
        END
        $$
        """
    )
    op.execute("DROP FUNCTION delete_old_queries()")
    # The roles stay: other databases on the same server may still use them.
    for grant in GRANTS:
        op.execute(f"REVOKE {grant.replace(' TO ', ' FROM ')}")
