from typing import Any

import pytest

from api.fakes import engine

QUESTION = {"question": "How many days of leave?"}
SUPPORTED = '{"P1": "supported"}'
UNKNOWN = "0" * 32


def test_an_answer_is_stored_and_can_be_rated(serve: Any) -> None:
    built = engine("Ten days [S1].", SUPPORTED)
    client = serve(built)
    client.post("/v1/ask", json=QUESTION)

    [(question, done)] = built.recorded
    rating = {
        "trace_id": done.trace_id,
        "rating": "down",
        "reason": "wrong",
        "comment": " wrong section ",
    }
    response = client.post("/v1/feedback", json=rating)

    assert question == QUESTION["question"]
    assert done.answer == "Ten days [S1]."
    assert response.status_code == 204
    assert built.rated[0].comment == "wrong section"


def test_search_only_answers_are_stored_too(serve: Any) -> None:
    built = engine(api={"generation_enabled": False})
    serve(built).post("/v1/ask", json=QUESTION)

    assert built.recorded[0][1].reason == "generation_off"


def test_an_unknown_answer_cannot_be_rated(serve: Any) -> None:
    response = serve(engine()).post("/v1/feedback", json={"trace_id": UNKNOWN, "rating": "up"})

    assert response.status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"trace_id": "abc", "rating": "up"},
        {"trace_id": UNKNOWN, "rating": "sideways"},
        {"trace_id": UNKNOWN, "rating": "up", "comment": "x" * 501},
        {"trace_id": UNKNOWN, "rating": "up", "reason": "rude"},
        {"trace_id": UNKNOWN, "rating": "up", "email": "a@b.example"},
    ],
)
def test_malformed_ratings_are_rejected(serve: Any, body: dict[str, str]) -> None:
    assert serve(engine()).post("/v1/feedback", json=body).status_code == 422


def test_a_page_link(serve: Any) -> None:
    body = serve(engine()).get("/v1/documents/leave-act/pages/1").json()

    assert body == {
        "url": "http://testserver/page-images/leave-act/1",
        "scale": 1.5,
        "page": 1,
        "page_count": 1,
    }


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("leave-act/pages/2", 404),
        ("other-act/pages/1", 404),
        ("leave-act/pages/0", 422),
        ("..%2F..%2Fetc/pages/1", 404),
        ("Leave_Act/pages/1", 422),
    ],
)
def test_other_pages_are_refused(serve: Any, path: str, status: int) -> None:
    assert serve(engine()).get(f"/v1/documents/{path}").status_code == status
