from collections.abc import Iterator

import psycopg
import pytest

from verity_rag.api.records import page_count, save_feedback, save_query
from verity_rag.api.schemas import DoneEvent, FeedbackRequest, ModelsOut, UsageOut

pytestmark = pytest.mark.integration

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"


@pytest.fixture(autouse=True)
def clean(connection: psycopg.Connection) -> Iterator[None]:
    yield
    connection.rollback()


def done(answer: str | None = "Ten days [S1].") -> DoneEvent:
    return DoneEvent(
        trace_id=TRACE,
        mode="answer",
        reason=None,
        abstained=answer is None,
        gate="model" if answer is None else None,
        answer=answer,
        sentences=[],
        sources=[],
        closest=[],
        models=ModelsOut(embedding="e", reranker=None, generator=None, verifier=None),
        usage=UsageOut(input_tokens=1000, output_tokens=50),
        latency_ms=4000,
        ttft_ms=900,
    )


def rating(value: str, comment: str | None = None) -> FeedbackRequest:
    body = {"trace_id": TRACE, "rating": value, "reason": "other", "comment": comment}
    return FeedbackRequest.model_validate(body)


def test_a_stored_question_has_no_identifiers(connection: psycopg.Connection) -> None:
    save_query(connection, "I am 853400937V, a@b.example. Leave?", done(), "model", "hash")

    row = connection.execute("SELECT question_redacted, answer, model FROM queries").fetchone()
    assert row == ("I am [nic], [email]. Leave?", "Ten days [S1].", "model")


def test_a_second_rating_replaces_the_first(connection: psycopg.Connection) -> None:
    save_query(connection, "Leave?", done(None), "model", "hash")

    assert save_feedback(connection, rating("up"))
    assert save_feedback(connection, rating("down", "call 0771234567"))

    rows = connection.execute("SELECT rating, comment FROM feedback").fetchall()
    assert rows == [(-1, "call [phone]")]


def test_an_unknown_answer_is_not_rated(connection: psycopg.Connection) -> None:
    assert not save_feedback(connection, rating("up"))


def test_deleting_a_question_deletes_its_rating(connection: psycopg.Connection) -> None:
    save_query(connection, "Leave?", done(), "model", "hash")
    save_feedback(connection, rating("up"))

    connection.execute("DELETE FROM queries")

    assert connection.execute("SELECT count(*) FROM feedback").fetchone() == (0,)


def test_an_unknown_document_has_no_pages(connection: psycopg.Connection) -> None:
    assert page_count(connection, "no-such-act") is None
