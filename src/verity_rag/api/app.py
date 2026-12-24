"""The FastAPI app (docs/design.md §8.8, §10): `uvicorn --factory verity_rag.api.app:create_app`."""

import logging
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Annotated, Any

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from opentelemetry.trace import Span
from slowapi.errors import RateLimitExceeded

from verity_rag import tracing
from verity_rag.api import answer, schemas
from verity_rag.api.engine import Engine, load_engine, serving_settings
from verity_rag.api.limits import BodyLimit, SecurityHeaders, make_limiter, too_many_requests
from verity_rag.config import ApiConfig
from verity_rag.pages import LOCAL_ROUTE, PageStoreError

Endpoint = Callable[..., Any]
DOCUMENT_ID = r"^[a-z0-9]+(-[a-z0-9]+)*$"  # as in corpus/sources.yaml

logger = logging.getLogger(__name__)

SSE_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}  # proxies must not buffer


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


EngineDep = Annotated[Engine, Depends(get_engine)]


def create_app(engine: Engine | None = None) -> FastAPI:
    """The app. Tests pass an engine; otherwise it is loaded from the config at startup."""
    settings = engine.settings if engine else serving_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        provider = tracing.setup_tracing()
        app.state.engine = engine or load_engine(settings)
        yield
        app.state.engine.close()
        if provider is not None:
            provider.shutdown()

    app = FastAPI(
        title="Verity RAG",
        version=version("verity-rag"),
        description="Questions about Sri Lanka's labour law, answered with page citations.",
        lifespan=lifespan,
        # FastAPI's own spans would wrap ours and trace every health check, and its logs
        # quote invalid requests.
        telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False},
    )
    app.add_exception_handler(psycopg.Error, _database_unavailable)
    app.add_exception_handler(PageStoreError, _pages_unavailable)
    limited = _add_protection(app, settings.api)
    app.post("/v1/ask", response_class=StreamingResponse, responses=ASK_RESPONSES)(limited(ask))
    app.post("/v1/search")(limited(search))
    app.post("/v1/feedback", status_code=204)(limited(feedback))
    app.get("/v1/documents/{document_id}/pages/{page}")(limited(document_page))
    if settings.api.pages.kind == "local":
        folder = settings.ingest.data_dir / "pages"
        app.mount(LOCAL_ROUTE, StaticFiles(directory=folder, check_dir=False))
    app.get("/healthz")(healthz)
    app.get("/readyz")(readyz)
    return app


def _add_protection(app: FastAPI, api: ApiConfig) -> Callable[[Endpoint], Endpoint]:
    """CORS, body size, headers and rate limits; returns the decorator that applies the
    rate limits, for everyone together and then per IP."""
    app.add_middleware(BodyLimit, max_bytes=api.max_body_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=api.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(SecurityHeaders)
    limiter = make_limiter(api.trusted_proxies)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, too_many_requests)

    def limited(endpoint: Endpoint) -> Endpoint:
        per_ip = limiter.limit(api.rate_limit_ip)(endpoint)
        both: Endpoint = limiter.limit(api.rate_limit_global, key_func=lambda: "everyone")(per_ip)
        return both

    return limited


ASK_RESPONSES: dict[int | str, dict[str, object]] = {
    200: {
        "description": "Server-sent events: `meta`, `token`, `verification`, then `done` or "
        "`error`. The bodies are `MetaEvent`, `TokenEvent`, `VerificationEvent`, `DoneEvent` "
        "and `ErrorEvent`.",
        "content": {"text/event-stream": {}},
    }
}


def ask(request: Request, body: schemas.AskRequest, engine: EngineDep) -> StreamingResponse:
    """Ask a question; the answer is streamed."""
    started = time.perf_counter()
    span = tracing.start(tracing.REQUEST)
    try:
        with tracing.inside(span):
            found = engine.search(body.question, rewrite=engine.settings.api.generation_enabled)
            with tracing.stage("guard", "guardrail"):
                search_only = engine.search_only(found)
    except Exception as error:
        tracing.fail(span, error)
        span.end()
        raise
    question = answer.Question(tracing.trace_id(span), body.question, found, started)

    def stream() -> Iterator[str]:
        try:
            events = answer.answer_events(engine, question, search_only)
            for event in tracing.within(span, events):
                if isinstance(event, schemas.DoneEvent):
                    engine.record(body.question, event)  # first, so its rating finds it
                    _describe(span, event, found.degraded)
                elif isinstance(event, schemas.ErrorEvent):
                    tracing.set_metadata(span, error=event.code)
                yield schemas.sse(event)
        finally:
            span.end()
            tracing.flush()

    return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)


def _describe(span: Span, done: schemas.DoneEvent, degraded: list[str]) -> None:
    """The outcome, on the request's span: what the dashboard charts (§13)."""
    tracing.set_metadata(
        span,
        mode=done.mode,
        reason=done.reason,
        daily_limit_reached=done.reason == "daily_limit",
        abstained=done.abstained,
        gate=done.gate,
        degraded=degraded or None,
        input_tokens=done.usage.input_tokens if done.usage else None,
        output_tokens=done.usage.output_tokens if done.usage else None,
        latency_ms=done.latency_ms,
        ttft_ms=done.ttft_ms,
    )


def search(
    request: Request, body: schemas.SearchRequest, engine: EngineDep
) -> schemas.SearchResponse:
    """The passages closest to a question, without an answer (no LLM call)."""
    with tracing.stage("verity_rag.search") as span:
        found = engine.search(body.question, rewrite=False)
    return schemas.SearchResponse(
        trace_id=tracing.trace_id(span),
        passages=engine.sources(found.chunks),
        degraded=found.degraded,
    )


def feedback(request: Request, body: schemas.FeedbackRequest, engine: EngineDep) -> None:
    """Rate an answer by its trace ID."""
    if not engine.feedback(body):
        raise HTTPException(404, "There is no such answer. Ratings close after 30 days.")


def document_page(
    request: Request,
    document_id: Annotated[str, PathParam(pattern=DOCUMENT_ID, max_length=100)],
    page: Annotated[int, PathParam(ge=1)],
    engine: EngineDep,
) -> schemas.PageOut:
    """A short-lived link to a page image."""
    found = engine.page(document_id, page, str(request.base_url))
    if found is None:
        raise HTTPException(404, "There is no image of this page.")
    return found


def healthz() -> dict[str, str]:
    """The process is up."""
    return {"status": "ok"}


def readyz(engine: EngineDep) -> JSONResponse:
    """The models are loaded and the database answers."""
    if engine.ready():
        return JSONResponse({"status": "ready"})
    return JSONResponse({"status": "database unavailable"}, status_code=503)


async def _database_unavailable(_: Request, error: Exception) -> JSONResponse:
    logger.error("Database error: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "The document index is unavailable. Try again in a few minutes."},
        status_code=503,
    )


async def _pages_unavailable(_: Request, error: Exception) -> JSONResponse:
    logger.error("Page images: %s", error)
    return JSONResponse(
        {"detail": "Page images are unavailable. Try again in a few minutes."}, status_code=503
    )
