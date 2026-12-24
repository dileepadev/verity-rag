"""The FastAPI app (docs/design.md §8.8, §10): `uvicorn --factory verity_rag.api.app:create_app`."""

import logging
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from verity_rag.api import answer, schemas
from verity_rag.api.engine import Engine, load_engine, serving_settings

logger = logging.getLogger(__name__)

SSE_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}  # proxies must not buffer


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


EngineDep = Annotated[Engine, Depends(get_engine)]


def create_app(engine: Engine | None = None) -> FastAPI:
    """The app. Tests pass an engine; otherwise it is loaded from the config at startup."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = engine or load_engine(serving_settings())
        yield
        app.state.engine.close()

    app = FastAPI(
        title="Verity RAG",
        version=version("verity-rag"),
        description="Questions about Sri Lanka's labour law, answered with page citations.",
        lifespan=lifespan,
    )
    app.add_exception_handler(psycopg.Error, _database_unavailable)
    app.post("/v1/ask", response_class=StreamingResponse, responses=ASK_RESPONSES)(ask)
    app.post("/v1/search")(search)
    app.get("/healthz")(healthz)
    app.get("/readyz")(readyz)
    return app


ASK_RESPONSES: dict[int | str, dict[str, object]] = {
    200: {
        "description": "Server-sent events: `meta`, `token`, `verification`, then `done` or "
        "`error`. The bodies are `MetaEvent`, `TokenEvent`, `VerificationEvent`, `DoneEvent` "
        "and `ErrorEvent`.",
        "content": {"text/event-stream": {}},
    }
}


def ask(body: schemas.AskRequest, engine: EngineDep) -> StreamingResponse:
    """Ask a question; the answer is streamed."""
    started = time.perf_counter()
    off = not engine.settings.api.generation_enabled
    found = engine.search(body.question, rewrite=not off)
    request = answer.Request(new_trace_id(), body.question, found, started)

    def stream() -> Iterator[str]:
        for event in answer.answer_events(engine, request, "generation_off" if off else None):
            yield schemas.sse(event)

    return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)


def search(body: schemas.SearchRequest, engine: EngineDep) -> schemas.SearchResponse:
    """The passages closest to a question, without an answer (no LLM call)."""
    found = engine.search(body.question, rewrite=False)
    return schemas.SearchResponse(
        trace_id=new_trace_id(), passages=engine.sources(found.chunks), degraded=found.degraded
    )


def healthz() -> dict[str, str]:
    """The process is up."""
    return {"status": "ok"}


def readyz(engine: EngineDep) -> JSONResponse:
    """The models are loaded and the database answers."""
    if engine.ready():
        return JSONResponse({"status": "ready"})
    return JSONResponse({"status": "database unavailable"}, status_code=503)


def new_trace_id() -> str:
    return uuid.uuid4().hex


async def _database_unavailable(_: Request, error: Exception) -> JSONResponse:
    logger.error("Database error: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "The document index is unavailable. Try again in a few minutes."},
        status_code=503,
    )
