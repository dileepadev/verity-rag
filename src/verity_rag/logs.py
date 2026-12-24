"""Log lines as JSON, one object each, with the trace they belong to (docs/design.md §13).
`severity` and `message` are the fields Google Cloud Logging reads."""

import json
import logging
import os

from verity_rag.tracing import current_trace_id

FORMAT_ENV = "LOG_FORMAT"


class JsonFormatter(logging.Formatter):
    """One JSON object per record."""

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "severity": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
        }
        if trace := current_trace_id():
            line["trace_id"] = trace
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def setup_logging() -> None:
    """JSON when `LOG_FORMAT=json` (deployments), plain lines otherwise."""
    handler = logging.StreamHandler()
    if os.environ.get(FORMAT_ENV) == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
