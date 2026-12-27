"""Protection for a public endpoint on free plans (docs/design.md §8.8, §14.2 LLM10):
rate limits per IP and for everyone together, a daily limit on generated answers, and
a cap on request bodies."""

import logging
from collections.abc import Awaitable, Callable, MutableMapping
from ipaddress import IPv6Address, ip_address, ip_network
from typing import Any

import psycopg
from slowapi import Limiter
from starlette.requests import Request
from starlette.responses import JSONResponse

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Scope, Receive, Send], Awaitable[None]]

logger = logging.getLogger(__name__)


def client_ip(request: Request, trusted_proxies: int) -> str:
    """The caller's address. Each trusted proxy appends the address it saw to
    `X-Forwarded-For`, so the caller is that many entries from the right; anything
    further left was sent by the caller and can be made up."""
    if trusted_proxies:
        forwarded = request.headers.get("x-forwarded-for", "")
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if len(hops) >= trusted_proxies:
            return hops[-trusted_proxies]
    return request.client.host if request.client else "unknown"


def caller(address: str) -> str:
    """Who an address counts as. One IPv6 customer gets at least a /64 network and can use
    any address in it, so the network counts as one caller."""
    try:
        parsed = ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, IPv6Address) and parsed.ipv4_mapped is None:
        return str(ip_network((int(parsed), 64), strict=False))
    return address


def make_limiter(trusted_proxies: int) -> Limiter:
    """A limiter with its counts in this process's memory; IPs are never stored elsewhere."""
    limiter = Limiter(key_func=lambda request: caller(client_ip(request, trusted_proxies)))
    limiter.logger.setLevel(logging.ERROR)  # its warnings name the caller's IP
    return limiter


async def too_many_requests(request: Request, _: Exception) -> JSONResponse:
    logger.warning("Rate limit reached: %s %s", request.method, request.url.path)
    return JSONResponse(
        {"detail": "Too many requests. Wait a minute and try again."},
        status_code=429,
        headers={"Retry-After": "60"},
    )


def take_answer(connection: psycopg.Connection, limit: int) -> bool:
    """Count one generated answer today (UTC), unless the limit is reached. One statement,
    so two requests can't both take the last one."""
    row = connection.execute(
        """
        INSERT INTO daily_usage (day, answers)
        SELECT (now() AT TIME ZONE 'utc')::date, 1 WHERE %(limit)s > 0
        ON CONFLICT (day) DO UPDATE SET answers = daily_usage.answers + 1
        WHERE daily_usage.answers < %(limit)s
        RETURNING answers
        """,
        {"limit": limit},
    ).fetchone()
    return row is not None


class BodyLimit:
    """Rejects a request whose body is larger than `max_bytes`, or doesn't say how large."""

    def __init__(self, app: App, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in {"POST", "PUT", "PATCH"}:
            length = dict(scope["headers"]).get(b"content-length", b"")
            if not length.isdigit():
                await _refuse(411, "Content-Length is required.")(scope, receive, send)
                return
            if int(length) > self.max_bytes:
                await _refuse(413, "The request is too large.")(scope, receive, send)
                return
        await self.app(scope, receive, send)


class SecurityHeaders:
    """Headers for every response (docs/design.md §14.3). The API returns no pages except
    its docs, which load their scripts from a CDN and so get no content policy."""

    HEADERS = (
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
    )
    POLICY = (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")

    def __init__(self, app: App) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = list(self.HEADERS)
                if scope["path"] not in {"/docs", "/redoc"}:
                    extra.append(self.POLICY)
                message = {**message, "headers": [*message["headers"], *extra]}
            await send(message)

        await self.app(scope, receive, with_headers if scope["type"] == "http" else send)


def _refuse(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)
