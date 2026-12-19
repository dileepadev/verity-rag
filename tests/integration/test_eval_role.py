import psycopg
import pytest

pytestmark = pytest.mark.integration


def test_the_eval_role_reads_the_index_and_writes_nothing(connection: psycopg.Connection) -> None:
    connection.execute("SET ROLE verity_rag_eval")
    try:
        assert connection.execute("SELECT count(*) FROM chunks").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM documents").fetchone() == (0,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("DELETE FROM chunks")
    finally:
        connection.rollback()
        connection.execute("RESET ROLE")
