import json
from pathlib import Path

import pytest

from verity_rag.evals.__main__ import main
from verity_rag.evals.run import QuestionResult, RetrievedRecord, RunMeta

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


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working folder with the repo's configs, so outputs land in `tmp_path`."""
    (tmp_path / "configs").symlink_to(REPO_ROOT / "configs")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_eval_without_a_golden_file_fails_cleanly(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["run", "--split", "dev"]) == 2
    assert "label and commit it first" in capsys.readouterr().err


def test_eval_refuses_a_golden_file_with_problems(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    golden = workdir / "golden.jsonl"
    golden.write_text('{"id": "q001", "split": "dev", "dataset_version": "v0"}\n', "utf-8")

    assert main(["run", "--golden", str(golden)]) == 1
    assert "run make check-golden" in capsys.readouterr().err


def test_report_without_runs_fails_cleanly(workdir: Path) -> None:
    assert main(["report"]) == 2


def test_report_writes_the_latest_run(workdir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    meta = RunMeta(
        run_id="E0-dev-a1b2c3d-12345678",
        experiment="E0",
        split="dev",
        started_at="2026-12-20T10:00:00+00:00",
        git_sha="a1b2c3d4e5f6",
        git_dirty=False,
        inputs_hash="1" * 64,
        config_hash="2" * 64,
        prompt_hashes={},
        dataset_path="golden.jsonl",
        dataset_version="v0",
        dataset_sha256="3" * 64,
        models={},
        embedding_model="embed",
        chunker_version="fixed-512-v1",
        retrieval_depth=50,
        generator_top_k=8,
        question_count=1,
    )
    hit = RetrievedRecord(
        chunk_id="c1", source_id="act", page_start=1, page_end=1, distance=0.1, hits=[0]
    )
    result = QuestionResult(
        id="q1",
        category="factoid",
        answerable=True,
        evidence_count=1,
        retrieved=[hit],
        retrieval_seconds=0.1,
        answer="Ten days [S1].",
        abstained=False,
        generation_error=None,
        generator=None,
        verdict="yes",
        judge_notes="",
        judge_error=None,
        judge=None,
    )
    run_dir = workdir / "evals/out" / meta.run_id
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(meta.model_dump_json(), encoding="utf-8")
    (run_dir / "results.jsonl").write_text(result.model_dump_json() + "\n", "utf-8")

    assert main(["report"]) == 0

    out = workdir / "evals/reports/2026-12-20-a1b2c3d-E0-dev.md"
    assert out.is_file()
    assert "| Recall@10 | 1.000 |" in out.read_text(encoding="utf-8")
    assert str(out) in capsys.readouterr().out
