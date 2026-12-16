"""Ingestion report: the per-document quality metrics from design §8.2."""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

ParseStatus = Literal["parsed", "skipped", "failed"]


@dataclass(frozen=True, slots=True)
class DocumentReport:
    """One document's line in the report."""

    source_id: str
    fetch: str  # new, changed, unchanged, not_modified, failed
    parse: ParseStatus
    pages: int = 0
    text_layer_pages: int = 0  # pages with extractable text before OCR
    ocr_pages: int = 0  # pages without a text layer, read by OCR
    tables: int = 0
    characters: int = 0
    seconds: float = 0.0
    index: str = "-"  # indexed, skipped, failed; "-" when not indexed
    chunks: int = 0
    error: str | None = None

    @property
    def text_layer_percent(self) -> float:
        return 100.0 * self.text_layer_pages / self.pages if self.pages else 0.0

    @property
    def average_characters(self) -> float:
        return self.characters / self.pages if self.pages else 0.0


def total(rows: Sequence[DocumentReport]) -> DocumentReport:
    """A summary row over all documents."""
    return DocumentReport(
        source_id="TOTAL",
        fetch=f"{len(rows)} documents",
        parse=_overall_parse(rows),
        pages=sum(row.pages for row in rows),
        text_layer_pages=sum(row.text_layer_pages for row in rows),
        ocr_pages=sum(row.ocr_pages for row in rows),
        tables=sum(row.tables for row in rows),
        characters=sum(row.characters for row in rows),
        seconds=sum(row.seconds for row in rows),
        index=_overall_index(rows),
        chunks=sum(row.chunks for row in rows),
    )


def _overall_parse(rows: Sequence[DocumentReport]) -> ParseStatus:
    """Failed if any document failed, parsed if any was parsed, otherwise skipped."""
    statuses = {row.parse for row in rows}
    if "failed" in statuses:
        return "failed"
    return "parsed" if "parsed" in statuses else "skipped"


def _overall_index(rows: Sequence[DocumentReport]) -> str:
    statuses = {row.index for row in rows}
    for status in ("failed", "indexed", "skipped"):
        if status in statuses:
            return status
    return "-"


_COLUMNS = (
    "source", "fetch", "parse", "pages", "text %", "ocr", "tables", "chars/pg", "sec",
    "index", "chunks",
)  # fmt: skip


def format_report(rows: Sequence[DocumentReport]) -> str:
    """A plain-text table, one line per document, then the totals."""
    lines = [_format_line(_COLUMNS)]
    for row in [*rows, total(rows)]:
        lines.append(
            _format_line(
                (
                    row.source_id,
                    row.fetch,
                    row.parse,
                    str(row.pages),
                    f"{row.text_layer_percent:.0f}",
                    str(row.ocr_pages),
                    str(row.tables),
                    f"{row.average_characters:.0f}",
                    f"{row.seconds:.1f}",
                    row.index,
                    str(row.chunks),
                )
            )
        )
    lines.extend(f"FAILED {row.source_id}: {row.error}" for row in rows if row.error)
    return "\n".join(lines) + "\n"


def _format_line(cells: Sequence[str]) -> str:
    source, *rest = cells
    return f"{source:<55} " + " ".join(f"{cell:>12}" for cell in rest)


def write_report(rows: Sequence[DocumentReport], path: Path) -> None:
    """Save the report as JSON, with the derived metrics included."""
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [
        {
            **asdict(row),
            "text_layer_percent": round(row.text_layer_percent, 1),
            "average_characters": round(row.average_characters, 1),
        }
        for row in [*rows, total(rows)]
    ]
    path.write_text(json.dumps(records, indent=2), encoding="utf-8")
