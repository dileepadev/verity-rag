"""`python -m verity_rag.api`: serve the API on `PORT` (`make run`; Cloud Run sets it)."""

import os

import uvicorn

from verity_rag.logs import setup_logging

if __name__ == "__main__":
    setup_logging()
    uvicorn.run(
        "verity_rag.api.app:create_app",
        factory=True,
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        log_config=None,  # through setup_logging
        access_log=False,  # its lines hold the caller's IP (docs/design.md §15.1)
    )
