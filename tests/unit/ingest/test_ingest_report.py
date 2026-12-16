import json
from pathlib import Path

from verity_rag.ingest.report import DocumentReport, format_report, total, write_report

ROWS = [
    DocumentReport(
        "act-a", "new", "parsed", pages=10, text_layer_pages=10, tables=2, characters=20000
    ),
    DocumentReport(
        "act-b", "new", "parsed", pages=4, text_layer_pages=0, ocr_pages=4, characters=4000
    ),
    DocumentReport("act-c", "failed", "failed", error="HTTP 404"),
]


def test_derived_metrics() -> None:
    assert ROWS[0].text_layer_percent == 100.0
    assert ROWS[0].average_characters == 2000.0
    assert ROWS[1].text_layer_percent == 0.0
    assert ROWS[2].average_characters == 0.0  # no pages: no division by zero


def test_total_sums_and_flags_failures() -> None:
    summary = total(ROWS)

    assert summary.pages == 14
    assert summary.ocr_pages == 4
    assert summary.tables == 2
    assert summary.parse == "failed"


def test_format_has_a_line_per_document_plus_totals_and_errors() -> None:
    text = format_report(ROWS)

    lines = text.splitlines()
    assert lines[0].startswith("source")
    assert any(line.startswith("act-b") for line in lines)
    assert any(line.startswith("TOTAL") for line in lines)
    assert "FAILED act-c: HTTP 404" in text


def test_write_report_includes_derived_metrics(tmp_path: Path) -> None:
    path = tmp_path / "reports" / "ingest.json"

    write_report(ROWS, path)

    records = json.loads(path.read_text(encoding="utf-8"))
    assert records[0]["text_layer_percent"] == 100.0
    assert records[-1]["source_id"] == "TOTAL"


def test_total_is_skipped_when_nothing_was_parsed() -> None:
    skipped = [DocumentReport("act-a", "not_modified", "skipped", pages=3)]

    assert total(skipped).parse == "skipped"


def test_index_columns_and_totals() -> None:
    rows = [
        DocumentReport("act-a", "new", "parsed", pages=2, index="indexed", chunks=4),
        DocumentReport("act-b", "not_modified", "skipped", pages=3, index="skipped", chunks=6),
    ]

    summary = total(rows)
    text = format_report(rows)

    assert (summary.index, summary.chunks) == ("indexed", 10)
    assert text.splitlines()[0].split()[-2:] == ["index", "chunks"]
    assert text.splitlines()[-1].split()[-2:] == ["indexed", "10"]
    assert total([DocumentReport("x", "failed", "failed")]).index == "-"
