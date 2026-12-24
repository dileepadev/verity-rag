"""Database connections from `DATABASE_URL` (12-factor: the URL is never in code or config)."""

import os

import psycopg
from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

DATABASE_URL_ENV = "DATABASE_URL"


class DatabaseConfigError(RuntimeError):
    """`DATABASE_URL` is not set."""


def database_url() -> str:
    """The libpq URL, e.g. `postgresql://user:password@localhost:5432/verity_rag`."""
    url = os.environ.get(DATABASE_URL_ENV, "").strip()
    if not url:
        raise DatabaseConfigError(f"Set {DATABASE_URL_ENV} (see .env.example)")
    return url


def sqlalchemy_url(url: str) -> str:
    """The same URL for SQLAlchemy and Alembic, with the psycopg 3 driver."""
    scheme, _, rest = url.partition("://")
    if scheme not in {"postgresql", "postgres", "postgresql+psycopg"}:
        raise DatabaseConfigError(f"Unsupported database URL scheme: {scheme!r}")
    return f"postgresql+psycopg://{rest}"


def connect(url: str | None = None) -> psycopg.Connection:
    """A connection with the `vector` type registered; the caller closes it."""
    connection = psycopg.connect(url or database_url())
    register_vector(connection)
    return connection


def connection_pool(url: str | None = None, *, max_size: int) -> ConnectionPool[psycopg.Connection]:
    """A pool of such connections for the API. It opens them in the background, so the
    app starts (and `/readyz` says so) even when the database is down."""
    return ConnectionPool(
        url or database_url(),
        min_size=1,
        max_size=max_size,
        timeout=5,
        configure=_configure,
        check=ConnectionPool.check_connection,
        open=True,
    )


def _configure(connection: psycopg.Connection) -> None:
    register_vector(connection)
    connection.commit()
