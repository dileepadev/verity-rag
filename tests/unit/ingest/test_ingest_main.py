from verity_rag.ingest.__main__ import _with_index
from verity_rag.ingest.index import IndexResult
from verity_rag.ingest.report import DocumentReport

ROW = DocumentReport("act", "not_modified", "skipped", pages=3)


def test_index_results_are_added_to_report_lines() -> None:
    assert _with_index(ROW, IndexResult("indexed", 7)).chunks == 7
    assert _with_index(ROW, IndexResult("skipped", 7)).index == "skipped"
    assert _with_index(ROW, None) == ROW


def test_an_index_failure_is_reported_with_its_error() -> None:
    failed = _with_index(ROW, RuntimeError("bad vector"))

    assert (failed.index, failed.error) == ("failed", "bad vector")
