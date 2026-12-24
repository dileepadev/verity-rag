from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from verity_rag.api.app import create_app
from verity_rag.api.engine import Engine


@pytest.fixture
def serve() -> Iterator[Any]:
    """`serve(engine)` returns a test client for it."""
    clients: list[TestClient] = []

    def start(built: Engine) -> TestClient:
        client = TestClient(create_app(built))
        client.__enter__()
        clients.append(client)
        return client

    yield start
    for client in clients:
        client.__exit__(None, None, None)
