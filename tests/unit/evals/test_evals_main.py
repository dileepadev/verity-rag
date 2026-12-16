import json
from pathlib import Path

import pytest

from verity_rag.evals.__main__ import main

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_template_then_check_reports_unlabelled_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(REPO_ROOT)
    out = tmp_path / "golden_v0.jsonl"

    assert main(["template", str(out)]) == 0
    assert main(["template", str(out)]) == 2  # never overwrites
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 50
    assert sum(row["split"] == "test" for row in rows) == 15
    assert all(row["answerable"] is None and row["gold_answer"] is None for row in rows)

    assert main(["check", str(out), "--no-quotes"]) == 1
    report = capsys.readouterr().out
    assert "50 questions, 0 fully labelled" in report
    assert "q001: not labelled yet: answerable, difficulty" in report
    assert "split: dev 35, test 15" in report


def test_check_without_a_file_fails_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(REPO_ROOT)

    assert main(["check", str(tmp_path / "missing.jsonl")]) == 2
