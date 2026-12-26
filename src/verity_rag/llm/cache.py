"""Disk cache for LLM calls, keyed by `hash(prompt + model + params)` (design §12.5)."""

import hashlib
import json
import logging
import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from verity_rag.llm.usage import Usage

logger = logging.getLogger(__name__)


def cache_key(request: Mapping[str, object]) -> str:
    """SHA-256 of the request as canonical JSON: any change to any field gives a new key."""
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ToolCall:
    """A function the model asks to have run; `arguments` is JSON it wrote, unchecked."""

    id: str
    name: str
    arguments: str


@dataclass(frozen=True, slots=True)
class CachedResponse:
    """A finished LLM response as stored on disk."""

    text: str
    finish_reason: str
    usage: Usage | None
    tool_calls: tuple[ToolCall, ...] = ()


class DiskCache:
    """One JSON file per call under `directory`, sharded by the key's first two characters."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def _path(self, key: str) -> Path:
        return self._directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> CachedResponse | None:
        """The stored response, or None if there is none or the file is unreadable."""
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            usage = data["usage"]
            return CachedResponse(
                text=str(data["text"]),
                finish_reason=str(data["finish_reason"]),
                usage=Usage.from_dict(usage) if usage is not None else None,
                tool_calls=tuple(ToolCall(**call) for call in data.get("tool_calls", [])),
            )
        except (OSError, ValueError, KeyError, TypeError):
            logger.warning("Ignoring unreadable LLM cache entry %s", path)
            return None

    def put(self, key: str, response: CachedResponse) -> None:
        """Store a response; the write is atomic, so a crash never leaves half a file."""
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "text": response.text,
            "finish_reason": response.finish_reason,
            "usage": response.usage.to_dict() if response.usage is not None else None,
            "tool_calls": [asdict(call) for call in response.tool_calls],
        }
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)
