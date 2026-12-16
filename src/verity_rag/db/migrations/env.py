"""Alembic environment: migrations are plain SQL, run online against DATABASE_URL."""

from alembic import context
from sqlalchemy import create_engine, pool

from verity_rag.db.session import database_url, sqlalchemy_url


def run_migrations() -> None:
    engine = create_engine(sqlalchemy_url(database_url()), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; set DATABASE_URL and run online.")
run_migrations()
