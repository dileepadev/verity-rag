"""`make ingest`: fetch every source, parse what changed, report on every document."""

import logging
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from verity_rag.config import IngestConfig
from verity_rag.ingest.fetch import (
    FetchError,
    Manifest,
    Opener,
    Source,
    fetch_source,
    load_sources,
    raw_path,
    urllib_opener,
)
from verity_rag.ingest.parse import (
    Converter,
    ParseStats,
    load_stats,
    parse_document,
    parser_fingerprint,
)
from verity_rag.ingest.report import DocumentReport

logger = logging.getLogger(__name__)

ConverterFactory = Callable[[IngestConfig], Converter]


def run(
    config: IngestConfig,
    root: Path,
    *,
    converter_factory: ConverterFactory,
    opener: Opener = urllib_opener,
) -> list[DocumentReport]:
    """Ingest every source; one failure is reported and the rest continue."""
    data_dir = root / config.data_dir
    sources = load_sources(root / config.sources, config.allowed_hosts)
    manifest = Manifest(data_dir / "manifest.json")
    fingerprint = parser_fingerprint(config)
    converter: Converter | None = None
    reports: list[DocumentReport] = []
    for source in sources:
        try:
            fetched = fetch_source(
                source,
                manifest.entries.get(source.id),
                data_dir / "raw",
                opener=opener,
                timeout=config.timeout_s,
            )
        except FetchError as error:
            logger.error("Fetch failed: %s", error)
            reports.append(DocumentReport(source.id, "failed", "failed", error=str(error)))
            continue
        entry = fetched.entry
        stats = load_stats(data_dir, source.id)
        if entry.parsed_fingerprint == fingerprint and stats is not None:
            manifest.entries[source.id] = entry
            manifest.save()
            reports.append(_report(source, fetched.status, "skipped", stats))
            continue
        if converter is None:
            converter = converter_factory(config)  # loads Docling's models: only when needed
        try:
            stats = _parse(source, entry.sha256, data_dir, converter, config)
        except Exception as error:  # one bad PDF must not stop the corpus
            logger.exception("Parse failed for %s", source.id)
            reports.append(DocumentReport(source.id, fetched.status, "failed", error=str(error)))
            continue
        manifest.entries[source.id] = replace(entry, parsed_fingerprint=fingerprint)
        manifest.save()
        reports.append(_report(source, fetched.status, "parsed", stats))
    return reports


def _parse(
    source: Source, sha256: str, data_dir: Path, converter: Converter, config: IngestConfig
) -> ParseStats:
    logger.info("Parsing %s", source.id)
    return parse_document(
        source, sha256, raw_path(data_dir / "raw", sha256), data_dir, converter, config.page_images
    )


def _report(source: Source, fetch: str, parse: str, stats: ParseStats) -> DocumentReport:
    return DocumentReport(
        source_id=source.id,
        fetch=fetch,
        parse="parsed" if parse == "parsed" else "skipped",
        pages=stats.pages,
        text_layer_pages=stats.text_layer_pages,
        ocr_pages=stats.ocr_pages,
        tables=stats.tables,
        characters=stats.characters,
        seconds=stats.seconds if parse == "parsed" else 0.0,
    )
