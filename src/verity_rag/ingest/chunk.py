"""Fixed-size chunking for the E0 baseline (docs/design.md §8.3, §12.4).

Items from `normalized.json` are joined in reading order and cut every `max_tokens`
tokens of the embedding model's tokenizer. Each chunk keeps the pages and bounding
boxes of the items it covers. Structure-aware chunking is E1 (#17).
"""

import hashlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from verity_rag.config import ChunkingConfig

SECTION_SEPARATOR = " > "
_SEPARATOR = -1  # owner of the newline tokens between items


class Tokenizer(Protocol):
    """The embedding model's tokenizer, without special tokens."""

    def encode(self, text: str) -> list[int]: ...

    def decode(self, token_ids: Sequence[int]) -> str: ...


@dataclass(frozen=True, slots=True)
class Chunk:
    """One chunk, ready to embed and store."""

    index: int  # position in its document
    content: str
    section_path: str | None
    page_start: int
    page_end: int
    bboxes: list[dict[str, float | int]]  # [{page, x0, y0, x1, y1}], top-left origin
    content_type: str  # "text" in E0; #17 keeps tables whole as "table"
    token_count: int

    @property
    def content_sha256(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()


def fixed_chunks(
    items: Sequence[dict[str, Any]], tokenizer: Tokenizer, config: ChunkingConfig
) -> list[Chunk]:
    """Cut one document's items into windows of `max_tokens`, `overlap_tokens` apart."""
    tokens: list[int] = []
    owners: list[int] = []  # for each token, the index of the item it came from
    for item_index, item in enumerate(items):
        text = item["text"].strip()
        if not text:
            continue
        if tokens:  # a newline between items, owned by neither
            separator = tokenizer.encode("\n")
            tokens.extend(separator)
            owners.extend([_SEPARATOR] * len(separator))
        ids = tokenizer.encode(text)
        tokens.extend(ids)
        owners.extend([item_index] * len(ids))
    step = config.max_tokens - config.overlap_tokens
    chunks: list[Chunk] = []
    for start in _window_starts(len(tokens), config.max_tokens, step):
        end = min(start + config.max_tokens, len(tokens))
        covered = [items[i] for i in sorted(set(owners[start:end]) - {_SEPARATOR})]
        if not covered:  # only separator tokens: nothing to keep
            continue
        content = tokenizer.decode(tokens[start:end])
        chunks.append(_chunk(len(chunks), content, covered, end - start))
    return chunks


def _window_starts(length: int, size: int, step: int) -> Iterator[int]:
    start = 0
    while start < length:
        yield start
        if start + size >= length:
            return
        start += step


def _chunk(index: int, content: str, items: Sequence[dict[str, Any]], tokens: int) -> Chunk:
    boxes = [
        {
            "page": provenance["page_no"],
            "x0": provenance["bbox"][0],
            "y0": provenance["bbox"][1],
            "x1": provenance["bbox"][2],
            "y1": provenance["bbox"][3],
        }
        for item in items
        for provenance in item["provenance"]
    ]
    pages = [int(box["page"]) for box in boxes]
    path = items[0]["section_path"]
    return Chunk(
        index=index,
        content=content.strip(),
        section_path=SECTION_SEPARATOR.join(path) if path else None,
        page_start=min(pages),
        page_end=max(pages),
        bboxes=boxes,
        content_type="text",
        token_count=tokens,
    )
