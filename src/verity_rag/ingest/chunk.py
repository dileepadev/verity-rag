"""Chunking (docs/design.md §8.3, §12.4): fixed windows (E0) or document structure (E1).

Fixed: items from `normalized.json` are joined in reading order and cut every
`max_tokens` tokens of the embedding model's tokenizer.

Structure: a section starts at a heading or at an item that opens with a section
number ("3. (1) ...", "5A. ..."). Sections are kept whole and merged with the next
one, within the same Part, only while the chunk is below `min_tokens`. A section
longer than `max_tokens` is split between items, then between sentences, with up
to `overlap_tokens` repeated; a table is its own chunk, split by rows with the
header row repeated when it is too long. Nothing is ever split mid-sentence unless
one sentence is longer than `max_tokens`.

With the layout cleanup (#69), an item's margin notes are put before its text,
and a section's margin title names it in the section path ("Section 5: Short
title").

Each chunk keeps the pages and bounding boxes of the items it covers. The
contextual header (E2) is built at indexing time from the document and the chunk's
section path.
"""

import hashlib
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

from verity_rag.config import ChunkingConfig

SECTION_SEPARATOR = " > "
_SEPARATOR = -1  # owner of the newline tokens between items
SECTION_START = re.compile(r"^\s*(\d{1,3}[A-Z]{0,2})\s*\.\s+\S")  # "3. (1) The", "5A. Where"
_SENTENCE_END = re.compile(r"(?<=[.;:])\s+(?=\S)")
_CITATION_AFTER = re.compile(r"\s*\[[^\]]*\]\s*$")  # "... Board. [§ 3,8 of 1971.]"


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
    content_type: str  # "text", or "table" for a table chunk (structure only)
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
        text = item_text(item)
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


def _chunk(
    index: int,
    content: str,
    items: Sequence[dict[str, Any]],
    tokens: int,
    section_path: str | None = None,
    content_type: str = "text",
) -> Chunk:
    """A chunk over `items`; by default its section path is the first item's."""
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
    if section_path is None:
        path = items[0]["section_path"]
        section_path = SECTION_SEPARATOR.join(path) if path else None
    return Chunk(
        index=index,
        content=content.strip(),
        section_path=section_path,
        page_start=min(pages),
        page_end=max(pages),
        bboxes=boxes,
        content_type=content_type,
        token_count=tokens,
    )


def chunk_document(
    items: Sequence[dict[str, Any]], tokenizer: Tokenizer, config: ChunkingConfig
) -> list[Chunk]:
    """Chunk one document with the configured strategy."""
    if config.strategy == "structure":
        return structure_chunks(items, tokenizer, config)
    return fixed_chunks(items, tokenizer, config)


def item_text(item: dict[str, Any]) -> str:
    """The item's text after the margin notes the layout cleanup attached to it (#69)."""
    return "\n".join([*item.get("margin_notes", []), item["text"].strip()]).strip()


def margin_title(item: dict[str, Any]) -> str | None:
    """The item's first margin note that is a title, not an amendment citation in
    brackets, without a citation after it or its final full stop."""
    for note in item.get("margin_notes", []):
        title = _CITATION_AFTER.sub("", note).rstrip(". ")
        if title and not title.startswith("["):
            return title
    return None


def contextual_header(title: str, effective_date: date | None, section_path: str | None) -> str:
    """The document and where the chunk sits in it, with no LLM call (docs/design.md §8.3,
    E2), e.g. `Factories Ordinance (in force from 2021-03-01) > PART II > Section 12`."""
    document = title + (f" (in force from {effective_date.isoformat()})" if effective_date else "")
    return SECTION_SEPARATOR.join([document, section_path] if section_path else [document])


@dataclass(frozen=True, slots=True)
class _Unit:
    """Text from one item (all of it, or a piece of a long one) and its size in tokens."""

    item: dict[str, Any]
    text: str
    tokens: int


@dataclass(slots=True)
class _Section:
    """Consecutive units of one section under one heading path, or one table."""

    part: tuple[str, ...]  # the heading path from the parser
    numbers: list[str]  # section numbers covered, e.g. ["5", "5A"]
    units: list[_Unit] = field(default_factory=list)
    table: bool = False
    titles: dict[str, str] = field(default_factory=dict)  # section number -> margin title

    def tokens(self, separator: int) -> int:
        return sum(unit.tokens for unit in self.units) + separator * (len(self.units) - 1)

    @property
    def label(self) -> str | None:
        """`Section 5`, `Section 5: Short title` or `Sections 5-7`; None before the
        first numbered section."""
        if not self.numbers:
            return None
        first, last = self.numbers[0], self.numbers[-1]
        if first != last:
            return f"Sections {first}-{last}"
        title = self.titles.get(first)
        return f"Section {first}: {title}" if title else f"Section {first}"


def structure_chunks(
    items: Sequence[dict[str, Any]], tokenizer: Tokenizer, config: ChunkingConfig
) -> list[Chunk]:
    """Chunk on headings and section numbers (E1); see the module docstring."""
    separator = len(tokenizer.encode("\n"))
    chunks: list[Chunk] = []
    for piece in _pack(_sections(items, tokenizer), config, tokenizer, separator):
        content = "\n".join(unit.text for unit in piece.units)
        covered = list({id(unit.item): unit.item for unit in piece.units}.values())
        path = [*piece.part, *([piece.label] if piece.label else [])]
        chunks.append(
            _chunk(
                len(chunks),
                content,
                covered,
                len(tokenizer.encode(content.strip())),
                SECTION_SEPARATOR.join(path) if path else None,
                "table" if piece.table else "text",
            )
        )
    return chunks


def _sections(items: Sequence[dict[str, Any]], tokenizer: Tokenizer) -> list[_Section]:
    """Split the items where a heading, a section number, a table or the heading path
    changes. Text after a table continues the section it interrupted."""
    sections: list[_Section] = []
    number: str | None = None
    titles: dict[str, str] = {}  # the margin title of each section number seen so far
    for item in items:
        text = item_text(item)
        if not text:
            continue
        unit = _Unit(item, text, len(tokenizer.encode(text)))
        part = tuple(item["section_path"])
        numbers = [number] if number else []
        if item["type"] == "table":
            sections.append(_Section(part, numbers, [unit], table=True))
            continue
        start = SECTION_START.match(item["text"])
        if start:
            number = start.group(1)
            numbers = [number]
            title = margin_title(item)
            if title:
                titles[number] = title
            else:
                titles.pop(number, None)  # numbering restarts in a schedule
        current = sections[-1] if sections else None
        if (
            current is None
            or current.table
            or current.part != part
            or start
            or item["type"] == "section_header"
        ):
            sections.append(_Section(part, numbers, [unit], titles=_titles(numbers, titles)))
        else:
            current.units.append(unit)
    return sections


def _titles(numbers: Sequence[str], titles: dict[str, str]) -> dict[str, str]:
    return {number: titles[number] for number in numbers if number in titles}


def _pack(
    sections: Sequence[_Section], config: ChunkingConfig, tokenizer: Tokenizer, separator: int
) -> list[_Section]:
    """Merge small sections and split long ones and tables into chunk-sized pieces."""
    pieces: list[_Section] = []
    current: _Section | None = None
    for section in sections:
        size = section.tokens(separator)
        if section.table or size > config.max_tokens:
            if current is not None:
                pieces.append(current)
                current = None
            if section.table:
                pieces.extend(_split_table(section, config, tokenizer))
            else:
                pieces.extend(_split_section(section, config, tokenizer, separator))
            continue
        if (
            current is not None
            and current.part == section.part
            and current.tokens(separator) < config.min_tokens
            and current.tokens(separator) + separator + size <= config.max_tokens
        ):
            current.units.extend(section.units)
            current.numbers.extend(n for n in section.numbers if n not in current.numbers)
            current.titles.update(section.titles)
            continue
        if current is not None:
            pieces.append(current)
        current = _Section(
            section.part, list(section.numbers), list(section.units), titles=dict(section.titles)
        )
    if current is not None:
        pieces.append(current)
    return pieces


def _split_section(
    section: _Section, config: ChunkingConfig, tokenizer: Tokenizer, separator: int
) -> list[_Section]:
    """Windows of whole units up to `max_tokens`, each repeating the previous window's
    last units up to `overlap_tokens`."""
    units = [part for unit in section.units for part in _fit(unit, config.max_tokens, tokenizer)]
    windows: list[list[_Unit]] = []
    start = 0
    while start < len(units):
        end, size = start + 1, units[start].tokens
        while end < len(units) and size + separator + units[end].tokens <= config.max_tokens:
            size += separator + units[end].tokens
            end += 1
        windows.append(units[start:end])
        if end == len(units):
            break
        back, repeated = end, 0
        while back - 1 > start and repeated + units[back - 1].tokens <= config.overlap_tokens:
            back -= 1
            repeated += units[back].tokens
        start = back
    return [
        _Section(section.part, list(section.numbers), window, titles=dict(section.titles))
        for window in windows
    ]


def _split_table(section: _Section, config: ChunkingConfig, tokenizer: Tokenizer) -> list[_Section]:
    """A table whole, or split by rows with its header row (and separator) repeated."""
    table = section.units[0]
    if table.tokens <= config.max_tokens:
        return [section]
    lines = table.text.splitlines()
    header, rows = lines[:2], lines[2:]
    pieces: list[_Section] = []
    batch: list[str] = []
    for row in rows:
        text = "\n".join([*header, *batch, row])
        if batch and len(tokenizer.encode(text)) > config.max_tokens:
            pieces.append(_table_piece(section, [*header, *batch], tokenizer))
            batch = []
        batch.append(row)
    if batch or not pieces:
        pieces.append(_table_piece(section, [*header, *batch], tokenizer))
    return [
        _Section(piece.part, piece.numbers, [unit], table=True)
        for piece in pieces
        for unit in _fit(piece.units[0], config.max_tokens, tokenizer)
    ]


def _table_piece(section: _Section, lines: Sequence[str], tokenizer: Tokenizer) -> _Section:
    text = "\n".join(lines)
    unit = _Unit(section.units[0].item, text, len(tokenizer.encode(text)))
    return _Section(section.part, list(section.numbers), [unit], table=True)


def _fit(unit: _Unit, max_tokens: int, tokenizer: Tokenizer) -> list[_Unit]:
    """The unit, or its sentences packed into pieces of at most `max_tokens`; a single
    sentence longer than that is cut by tokens."""
    if unit.tokens <= max_tokens:
        return [unit]
    pieces: list[_Unit] = []
    batch = ""
    for sentence in _SENTENCE_END.split(unit.text):
        joined = f"{batch} {sentence}" if batch else sentence
        if len(tokenizer.encode(joined)) <= max_tokens:
            batch = joined
            continue
        if batch:
            pieces.append(_Unit(unit.item, batch, len(tokenizer.encode(batch))))
        ids = tokenizer.encode(sentence)
        while len(ids) > max_tokens:
            head = tokenizer.decode(ids[:max_tokens])
            pieces.append(_Unit(unit.item, head, max_tokens))
            ids = ids[max_tokens:]
        batch = tokenizer.decode(ids)
    if batch:
        pieces.append(_Unit(unit.item, batch, len(tokenizer.encode(batch))))
    return pieces
