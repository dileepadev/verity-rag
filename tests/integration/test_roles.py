"""What the API's and ingestion's database roles can and can't do (docs/design.md §9)."""

from collections.abc import Iterator
from importlib import import_module

import psycopg
import pytest
from psycopg.errors import InsufficientPrivilege

from verity_rag.api.limits import take_answer
from verity_rag.api.records import page_count, save_feedback, save_query
from verity_rag.api.schemas import DoneEvent, FeedbackRequest, ModelsOut

pytestmark = pytest.mark.integration

TRACE = "a" * 32


@pytest.fixture
def as_app(connection: psycopg.Connection) -> Iterator[psycopg.Connection]:
    connection.execute("SET LOCAL ROLE verity_rag_app")
    yield connection
    connection.rollback()


@pytest.fixture
def as_ingest(connection: psycopg.Connection) -> Iterator[psycopg.Connection]:
    connection.execute("SET LOCAL ROLE verity_rag_ingest")
    yield connection
    connection.rollback()


def _done() -> DoneEvent:
    return DoneEvent(
        trace_id=TRACE,
        mode="answer",
        reason=None,
        answer="Yes.",
        abstained=False,
        gate=None,
        sentences=[],
        sources=[],
        closest=[],
        models=ModelsOut(embedding="e", reranker=None, generator=None, verifier=None),
        usage=None,
        latency_ms=5,
        ttft_ms=None,
    )


def _feedback(rating: str) -> FeedbackRequest:
    return FeedbackRequest.model_validate({"trace_id": TRACE, "rating": rating})


def test_the_app_role_can_do_everything_the_api_does(as_app: psycopg.Connection) -> None:
    assert as_app.execute("SELECT count(*) FROM chunks").fetchone() == (0,)
    assert page_count(as_app, "no-such-act") is None
    assert take_answer(as_app, 1000)
    save_query(as_app, "How much leave?", _done(), "a-model", "abc")
    assert save_feedback(as_app, _feedback("up"))
    assert save_feedback(as_app, _feedback("down"))  # replaces the first


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT question_redacted FROM queries",
        "SELECT answer FROM queries",
        "UPDATE queries SET answer = ''",
        "DELETE FROM queries",
        "DELETE FROM feedback",
        "DELETE FROM chunks",
        "UPDATE documents SET title = ''",
        "SELECT delete_old_queries()",
        "CREATE TABLE extra (id int)",
    ],
)
def test_the_app_role_can_do_nothing_else(as_app: psycopg.Connection, statement: str) -> None:
    with pytest.raises(InsufficientPrivilege):
        as_app.execute(statement)


def test_the_ingest_role_writes_the_index(as_ingest: psycopg.Connection) -> None:
    as_ingest.execute("UPDATE documents SET superseded_by = NULL")
    as_ingest.execute("DELETE FROM chunks")
    as_ingest.execute("DELETE FROM documents")


@pytest.mark.parametrize("table", ["queries", "feedback", "daily_usage"])
def test_the_ingest_role_cannot_read_what_people_asked(
    as_ingest: psycopg.Connection, table: str
) -> None:
    with pytest.raises(InsufficientPrivilege):
        as_ingest.execute(f"SELECT * FROM {table}")


def test_retention_deletes_questions_after_30_days(connection: psycopg.Connection) -> None:
    for age, trace in ((29, "b" * 32), (31, "c" * 32)):
        save_query(
            connection,
            "A question",
            _done().model_copy(update={"trace_id": trace}),
            "a-model",
            "abc",
        )
        save_feedback(connection, _feedback("up").model_copy(update={"trace_id": trace}))
        connection.execute(
            "UPDATE queries SET created_at = now() - make_interval(days => %s) WHERE trace_id = %s",
            (age, trace),
        )
    connection.execute("SELECT delete_old_queries()")
    kept = connection.execute(
        "SELECT q.trace_id FROM queries q JOIN feedback f ON f.query_id = q.id "
        "WHERE q.trace_id IN (%s, %s)",
        ("b" * 32, "c" * 32),
    ).fetchall()
    connection.rollback()
    assert kept == [("b" * 32,)]


def test_supabase_api_roles_lose_every_table(connection: psycopg.Connection) -> None:
    migration = import_module("verity_rag.db.migrations.versions.0007_revoke_service_role")
    connection.execute("CREATE ROLE service_role")  # as on Supabase, with its default grants
    connection.execute("GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role")
    connection.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO service_role"
    )

    connection.execute(migration.REVOKE)
    connection.execute("CREATE TABLE added_later (id int)")

    granted = connection.execute(
        "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
        "WHERE table_schema = 'public' AND grantee = 'service_role'"
    ).fetchall()
    connection.rollback()
    assert granted == []
