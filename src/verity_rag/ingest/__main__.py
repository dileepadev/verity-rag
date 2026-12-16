"""`python -m verity_rag.ingest`: run ingestion and print the report (`make ingest`)."""

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.ingest.parse import DoclingParser
from verity_rag.ingest.pipeline import run
from verity_rag.ingest.report import format_report, write_report


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    root = Path.cwd()
    config = load_settings(root / DEFAULT_CONFIG_PATH).ingest
    reports = run(config, root, converter_factory=DoclingParser)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report_path = root / config.data_dir / "reports" / f"ingest-{stamp}.json"
    write_report(reports, report_path)
    sys.stdout.write(format_report(reports))
    sys.stdout.write(f"Report saved to {report_path.relative_to(root)}\n")
    return 1 if any(report.parse == "failed" for report in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
