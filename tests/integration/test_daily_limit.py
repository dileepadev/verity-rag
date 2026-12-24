from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from verity_rag.api.limits import take_answer

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def no_answers_yet(connection: psycopg.Connection) -> Iterator[None]:
    connection.execute("TRUNCATE daily_usage")
    connection.commit()
    yield
    connection.rollback()
    connection.execute("TRUNCATE daily_usage")
    connection.commit()


def test_answers_stop_at_the_daily_limit(connection: psycopg.Connection) -> None:
    assert [take_answer(connection, 2) for _ in range(4)] == [True, True, False, False]


def test_a_limit_of_zero_allows_none(connection: psycopg.Connection) -> None:
    assert not take_answer(connection, 0)


def test_yesterdays_answers_do_not_count(connection: psycopg.Connection) -> None:
    connection.execute("INSERT INTO daily_usage VALUES ((now() AT TIME ZONE 'utc')::date - 1, 99)")
    assert take_answer(connection, 1)


def test_two_requests_cannot_take_the_last_answer(database: str) -> None:
    def take(_: int) -> bool:
        with psycopg.connect(database) as connection:
            return take_answer(connection, 3)

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(take, range(16))) == 3
