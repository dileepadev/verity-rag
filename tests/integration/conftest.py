"""Integration tests against real Postgres with pgvector (`make up`, then `make test-integration`).

They use a separate database, `[name]_test` next to the one in DATABASE_URL, so the
development index is never touched. The schema is rebuilt with Alembic once per session.
"""

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql

from verity_rag.db.session import DATABASE_URL_ENV, connect, database_url

REPO_ROOT = Path(__file__).resolve().parents[2]


def _test_url(url: str) -> str:
    base, _, database = url.rpartition("/")
    name = database.split("?")[0]
    return f"{base}/{name}_test"


@pytest.fixture(scope="session")
def database(monkeypatch_session: pytest.MonkeyPatch) -> str:
    """A freshly migrated test database; its URL."""
    url = database_url()
    test_url = _test_url(url)
    name = test_url.rsplit("/", 1)[1]
    with psycopg.connect(url, autocommit=True) as admin:
        exists = admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if exists is None:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    monkeypatch_session.setenv(DATABASE_URL_ENV, test_url)
    alembic = Config(str(REPO_ROOT / "alembic.ini"))
    command.downgrade(alembic, "base")
    command.upgrade(alembic, "head")
    return test_url


@pytest.fixture(scope="session")
def monkeypatch_session() -> Iterator[pytest.MonkeyPatch]:
    with pytest.MonkeyPatch.context() as patch:
        yield patch


@pytest.fixture
def connection(database: str) -> Iterator[psycopg.Connection]:
    """A connection to an empty index."""
    with connect(database) as conn:
        conn.execute("TRUNCATE documents CASCADE")
        conn.commit()
        yield conn
