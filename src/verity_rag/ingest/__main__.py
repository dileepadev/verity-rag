"""`python -m verity_rag.ingest`: fetch, parse and index the corpus, then print the report.

`make ingest`. Indexing needs Postgres (`make up`, `make migrate`) and `DATABASE_URL`.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from verity_rag.config import DEFAULT_CONFIG_PATH, Settings, experiment_path, load_settings
from verity_rag.db.session import connect
from verity_rag.ingest.embed import SentenceTransformerEmbedder
from verity_rag.ingest.fetch import load_sources
from verity_rag.ingest.index import IndexResult, index_corpus
from verity_rag.ingest.parse import DoclingParser
from verity_rag.ingest.pipeline import run
from verity_rag.ingest.report import DocumentReport, format_report, write_report


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    parser = argparse.ArgumentParser(description="Fetch, parse and index the corpus.")
    parser.add_argument("--experiment", "-e", help="e.g. E0: merge configs/experiments/E0.yaml")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    root = Path.cwd()
    experiment = experiment_path(args.experiment, root) if args.experiment else None
    settings = load_settings(root / DEFAULT_CONFIG_PATH, experiment)
    reports = run(settings.ingest, root, converter_factory=DoclingParser)
    reports = _index(settings, root, reports)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_path = root / settings.ingest.data_dir / "reports" / f"ingest-{stamp}.json"
    write_report(reports, report_path)
    sys.stdout.write(format_report(reports))
    sys.stdout.write(f"Report saved to {report_path.relative_to(root)}\n")
    failed = any("failed" in (report.parse, report.index) for report in reports)
    return 1 if failed else 0


def _index(settings: Settings, root: Path, reports: list[DocumentReport]) -> list[DocumentReport]:
    """Index every parsed document and add the outcome to its report line."""
    config = settings.ingest
    sources = load_sources(root / config.sources, config.allowed_hosts)
    with connect() as connection:
        results = index_corpus(
            connection,
            sources,
            root / config.data_dir / "parsed",
            model_factory=lambda: SentenceTransformerEmbedder(settings.embedding),
            model_name=settings.embedding.model,
            chunking=settings.chunking,
        )
    return [_with_index(report, results.get(report.source_id)) for report in reports]


def _with_index(report: DocumentReport, result: IndexResult | Exception | None) -> DocumentReport:
    if result is None:
        return report
    if isinstance(result, Exception):
        return replace(report, index="failed", error=report.error or str(result))
    return replace(report, index=result.status, chunks=result.chunks)


if __name__ == "__main__":
    sys.exit(main())
