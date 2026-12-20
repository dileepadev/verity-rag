import json
from pathlib import Path

import pytest

from verity_rag.config import load_settings
from verity_rag.evals.__main__ import main
from verity_rag.evals.golden import count_test_questions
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
    golden = load_settings().evals.golden  # the template follows the golden set in use
    test = count_test_questions(golden.size, golden.test_fraction)
    assert len(rows) == golden.size
    assert sum(row["split"] == "test" for row in rows) == test
    assert all(row["answerable"] is None and row["gold_answer"] is None for row in rows)

    assert main(["check", str(out), "--no-quotes"]) == 1
    report = capsys.readouterr().out
    assert f"{golden.size} questions, 0 fully labelled" in report
    assert "q001: not labelled yet: answerable, difficulty" in report
    assert f"split: dev {golden.size - test}, test {test}" in report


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


def write_run(workdir: Path, split: str = "dev", **result_fields: object) -> RunMeta:
    """A finished one-question run in `evals/out`."""
    meta = RunMeta(
        run_id=f"E0-{split}-a1b2c3d-12345678",
        experiment="E0",
        split=split,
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
        smoke_ids=["q1"] if split == "smoke" else [],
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
    ).model_copy(update=result_fields)
    run_dir = workdir / "evals/out" / meta.run_id
    run_dir.mkdir(parents=True)
    (run_dir / "run.json").write_text(meta.model_dump_json(), encoding="utf-8")
    (run_dir / "results.jsonl").write_text(result.model_dump_json() + "\n", "utf-8")
    return meta


def test_report_writes_the_latest_run(workdir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_run(workdir)

    assert main(["report"]) == 0

    out = workdir / "evals/reports/2026-12-20-a1b2c3d-E0-dev.md"
    assert out.is_file()
    assert out.with_suffix(".json").is_file()
    assert "| Recall@10 | 1.000 |" in out.read_text(encoding="utf-8")
    assert str(out) in capsys.readouterr().out


def thresholds(workdir: Path, absolute: dict[str, float]) -> None:
    (workdir / "evals").mkdir(exist_ok=True)
    limits = "".join(f"\n  {name}: {value}" for name, value in absolute.items()) or " {}"
    (workdir / "evals/thresholds.yaml").write_text(
        f"absolute:{limits}\nregression:\n  baseline: evals/baseline.json\n"
        "smoke:\n  size: 20\n  seed: 16\n",
        encoding="utf-8",
    )


def test_gate_without_a_smoke_run_fails_cleanly(workdir: Path) -> None:
    write_run(workdir, split="dev")

    assert main(["gate"]) == 2


def test_gate_passes_writes_smoke_json_and_the_comment(
    workdir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_run(workdir, split="smoke")
    thresholds(workdir, {"recall_at_10_min": 0.9})

    assert main(["gate"]) == 0

    out = workdir / "evals/out/smoke"
    smoke = json.loads((out / "smoke.json").read_text(encoding="utf-8"))
    assert smoke["smoke_ids"] == ["q1"]
    assert smoke["metrics"]["recall_at_10"] == 1.0
    assert (out / "smoke.md").read_text(encoding="utf-8") == capsys.readouterr().out
    assert "✅ Eval gate passed" in (out / "smoke.md").read_text(encoding="utf-8")


def test_gate_fails_a_run_past_a_limit(workdir: Path) -> None:
    write_run(workdir, split="smoke", abstained=True)  # a false refusal
    thresholds(workdir, {"false_refusal_max": 0.1})

    assert main(["gate"]) == 1
    assert "❌ Eval gate failed" in (workdir / "evals/out/smoke/smoke.md").read_text("utf-8")


def test_gate_compares_with_the_baseline_it_is_given(workdir: Path) -> None:
    meta = write_run(workdir, split="smoke")
    thresholds(workdir, {})
    yaml_text = (workdir / "evals/thresholds.yaml").read_text(encoding="utf-8")
    (workdir / "evals/thresholds.yaml").write_text(
        yaml_text.replace(
            "  baseline: evals/baseline.json\n",
            "  baseline: evals/baseline.json\n  max_drop: 0.03\n  metrics: [recall_at_10]\n",
        ),
        encoding="utf-8",
    )
    base = {
        "run_id": "base",
        "git_sha": "0000000",
        "dataset_sha256": meta.dataset_sha256,
        "smoke_ids": ["q1"],
        "retrieval_questions": 1,
        "answered_questions": 1,
        "metrics": {"recall_at_10": 1.0},
    }
    main_baseline = workdir / "main-baseline.json"
    main_baseline.write_text(json.dumps(base), encoding="utf-8")

    assert main(["gate", "--baseline", str(main_baseline)]) == 0

    main_baseline.write_text(json.dumps(base | {"metrics": {"recall_at_10": 1.5}}), "utf-8")
    assert main(["gate", "--baseline", str(main_baseline)]) == 1


def test_gate_refuses_an_unfinished_run(workdir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    meta = write_run(workdir, split="smoke")
    run_json = workdir / "evals/out" / meta.run_id / "run.json"
    run_json.write_text(meta.model_copy(update={"question_count": 2}).model_dump_json(), "utf-8")
    thresholds(workdir, {})

    assert main(["gate"]) == 2
    assert "unfinished" in capsys.readouterr().err


def test_ablations_writes_the_table_from_the_summaries(workdir: Path) -> None:
    write_run(workdir)
    assert main(["report"]) == 0

    assert main(["ablations"]) == 0

    table = (workdir / "evals/ablations.md").read_text(encoding="utf-8")
    assert "| E0 | Baseline: fixed 512-token chunks, dense only, no rerank | all | 1.000 |" in table


def test_a_retrieval_only_run_never_calls_the_llm() -> None:
    from verity_rag.evals.__main__ import NoLLM

    with pytest.raises(RuntimeError, match="retrieval-only"):
        NoLLM().complete("generator", [])
