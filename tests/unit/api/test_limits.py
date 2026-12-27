from typing import Any

import pytest
from starlette.requests import Request

from api.fakes import chunk, engine
from verity_rag.api.engine import Found, serving_settings
from verity_rag.api.limits import caller, client_ip

SUPPORTED = '{"P1": "supported"}'
QUESTION = {"question": "How many days of leave?"}


def request_from(peer: str, forwarded: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234)})


@pytest.mark.parametrize(
    ("forwarded", "proxies", "expected"),
    [
        ("1.1.1.1", 0, "10.0.0.1"),  # no trusted proxy: the header is the caller's claim
        ("1.1.1.1", 1, "1.1.1.1"),
        ("6.6.6.6, 1.1.1.1", 1, "1.1.1.1"),  # a made-up entry stays on the left
        ("1.1.1.1", 2, "10.0.0.1"),
        (None, 1, "10.0.0.1"),
    ],
)
def test_the_client_ip_comes_from_the_trusted_proxy(
    forwarded: str | None, proxies: int, expected: str
) -> None:
    assert client_ip(request_from("10.0.0.1", forwarded), proxies) == expected


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("1.1.1.1", "1.1.1.1"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:ffff::9", "2001:db8:1:2::/64"),  # the same customer
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("::ffff:1.1.1.1", "::ffff:1.1.1.1"),  # an IPv4 address, not a network
        ("unknown", "unknown"),
    ],
)
def test_an_ipv6_network_counts_as_one_caller(address: str, expected: str) -> None:
    assert caller(address) == expected


def test_a_refused_caller_is_logged_without_the_ip(
    serve: Any, caplog: pytest.LogCaptureFixture
) -> None:
    client = serve(engine(api={"rate_limit_ip": "1/minute", "trusted_proxies": 1}))

    codes = [
        client.post("/v1/search", json=QUESTION, headers={"X-Forwarded-For": ip}).status_code
        for ip in ("2001:db8::1", "2001:db8::2")
    ]

    assert codes == [200, 429]
    assert "Rate limit reached: POST /v1/search" in caplog.text
    assert "2001:db8" not in caplog.text


def test_one_ip_is_limited_and_another_is_not(serve: Any) -> None:
    client = serve(engine(api={"rate_limit_ip": "2/minute", "trusted_proxies": 1}))

    def search(ip: str) -> Any:
        return client.post("/v1/search", json=QUESTION, headers={"X-Forwarded-For": ip})

    assert [search("1.1.1.1").status_code for _ in range(3)] == [200, 200, 429]
    assert search("2.2.2.2").status_code == 200
    assert search("1.1.1.1").headers["retry-after"] == "60"


def test_the_global_limit_covers_every_ip(serve: Any) -> None:
    client = serve(engine(api={"rate_limit_global": "2/minute", "trusted_proxies": 1}))

    codes = [
        client.post(
            "/v1/search", json=QUESTION, headers={"X-Forwarded-For": f"1.1.1.{n}"}
        ).status_code
        for n in range(3)
    ]

    assert codes == [200, 200, 429]


def test_health_checks_are_not_limited(serve: Any) -> None:
    client = serve(engine(api={"rate_limit_ip": "1/minute"}))

    assert {client.get("/healthz").status_code for _ in range(5)} == {200}


def test_search_only_once_the_daily_answers_are_used(serve: Any) -> None:
    built = engine("Ten days [S1].", SUPPORTED)
    built.answers_left = 1
    client = serve(built)

    first = client.post("/v1/ask", json=QUESTION).text
    second = client.post("/v1/ask", json=QUESTION).text

    assert '"mode":"answer"' in first.replace(" ", "")
    assert '"reason":"daily_limit"' in second.replace(" ", "")
    assert "event: token" not in second


def test_a_question_declined_by_gate_1_uses_no_daily_answer(serve: Any) -> None:
    built = engine()
    built.found = Found([chunk(1, 0.001)])

    serve(built).post("/v1/ask", json=QUESTION)

    assert built.answers_left == 100


def test_a_large_or_unsized_body_is_refused(serve: Any) -> None:
    client = serve(engine(api={"max_body_bytes": 100}))

    large = client.post("/v1/ask", content=b"x" * 101)
    unsized = client.post("/v1/ask", content=iter([b"{}"]))

    assert (large.status_code, unsized.status_code) == (413, 411)


def test_only_the_web_app_may_call_from_a_browser(serve: Any) -> None:
    client = serve(engine(api={"allowed_origins": ["https://app.example"]}))

    def preflight(origin: str) -> Any:
        headers = {"Origin": origin, "Access-Control-Request-Method": "POST"}
        return client.options("/v1/ask", headers=headers)

    allowed = preflight("https://app.example").headers
    assert allowed["access-control-allow-origin"] == "https://app.example"
    assert "access-control-allow-origin" not in preflight("https://evil.example").headers


def test_errors_a_browser_must_read_carry_cors_headers(serve: Any) -> None:
    settings: dict[str, object] = {
        "allowed_origins": ["https://app.example"],
        "rate_limit_ip": "1/minute",
    }
    client = serve(engine(api=settings))
    origin = {"Origin": "https://app.example"}

    client.post("/v1/search", json=QUESTION, headers=origin)
    refused = client.post("/v1/search", json=QUESTION, headers=origin)

    assert refused.status_code == 429
    assert refused.headers["access-control-allow-origin"] == "https://app.example"


def test_every_response_has_security_headers(serve: Any) -> None:
    client = serve(engine())

    for response in (client.get("/healthz"), client.get("/nowhere")):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert "default-src 'none'" in response.headers["content-security-policy"]
    assert "content-security-policy" not in client.get("/docs").headers


def test_a_deployment_sets_limits_with_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DAILY_REQUEST_LIMIT", "5")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example, https://b.example")
    monkeypatch.setenv("TRUSTED_PROXIES", "1")

    api = serving_settings().api

    assert api.daily_request_limit == 5
    assert api.allowed_origins == ["https://a.example", "https://b.example"]
    assert api.trusted_proxies == 1
