"""E9: the question sample, and the comparison of repeated runs."""

from pathlib import Path
from typing import Any

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.evals.golden import GoldenRecord, load_golden
from verity_rag.evals.modes import mode_sample, render_modes, unstable, with_router
from verity_rag.evals.run import AgentRecord, CallRecord, QuestionResult, RunMeta

REPO_ROOT = Path(__file__).resolve().parents[3]
SETTINGS = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)


def result(item_id: str, verdict: str, category: str = "multi_hop", **fields: Any) -> Any:
    values: dict[str, Any] = {
        "id": item_id,
        "category": category,
        "answerable": True,
        "evidence_count": 1,
        "retrieved": [],
        "sources": [],
        "abstained": False,
        "answer": "Ten days [S1].",
        "verdict": verdict,
        "retrieval_seconds": 2.0,
        "generator": CallRecord(
            model="m",
            cached=False,
            input_tokens=900,
            output_tokens=100,
            reasoning_tokens=60,
            seconds=3.0,
        ),
    }
    return QuestionResult.model_construct(**(values | fields))


def run(experiment: str, *results: QuestionResult) -> Any:
    meta = RunMeta.model_construct(run_id=f"{experiment}-run", experiment=experiment)
    return meta, list(results)


def dev_records() -> list[GoldenRecord]:
    records, _ = load_golden(REPO_ROOT / SETTINGS.evals.golden.path)
    return [record for record in records if record.split == "dev"]


def test_the_sample_is_half_multi_hop_and_always_the_same() -> None:
    records = dev_records()

    sample = mode_sample(records, SETTINGS.evals.modes)

    assert len(sample) == SETTINGS.evals.modes.multi_hop + SETTINGS.evals.modes.other
    hops = [record for record in sample if record.category == "multi_hop"]
    assert len(hops) == SETTINGS.evals.modes.multi_hop
    assert len({record.category for record in sample}) > 3
    assert mode_sample(list(reversed(records)), SETTINGS.evals.modes) == sample


AGENT = AgentRecord(
    model="m",
    tools=["search", "read_section"],
    turns=3,
    cached=False,
    input_tokens=4000,
    output_tokens=200,
    declined=False,
)


def test_the_report_compares_the_modes_over_their_runs() -> None:
    fixed = [run("E9-fixed", result("q001", "no"), result("q002", "yes", "factoid"))] * 2
    agentic = [
        run("E9", result("q001", verdict, agent=AGENT), result("q002", "yes", "factoid"))
        for verdict in ("yes", "no")
    ]

    report = render_modes([*fixed, *agentic], SETTINGS.evals.run)

    all_questions, multi_hop = report.split("## Multi-hop questions: 1")
    assert "| E9-fixed | 0.50 (0.50 to 0.50) |" in all_questions
    assert "| E9 | 0.75 (0.50 to 1.00) |" in all_questions
    assert "| 5,200 (5,200 to 5,200) | 2.0 (2.0 to 2.0) | 5 (5 to 5) | 1 of 1 |" in multi_hop
    assert "Correctness, E9 minus E9-fixed: +0.50" in multi_hop
    assert "| q001 | multi_hop | 0.00 | 0.50 |" in report
    assert "| q002 |" not in report


def test_the_router_takes_the_agentic_result_for_the_questions_it_picks() -> None:
    fixed = run("E9-fixed", result("q001", "no"), result("q002", "yes"))
    agentic = run("E9", result("q001", "yes", agent=AGENT), result("q002", "no", agent=AGENT))

    runs = with_router([agentic, fixed], {"q001"})

    meta, routed = runs[-1]
    assert (meta.experiment, len(runs)) == ("E10", 3)
    assert [(r.id, r.verdict, r.agent is not None) for r in routed] == [
        ("q001", "yes", True),
        ("q002", "yes", False),
    ]
    report = render_modes(runs, SETTINGS.evals.run)
    assert "| E10 | 1.00 (1.00 to 1.00) |" in report


def test_a_question_is_unstable_when_its_verdict_changes() -> None:
    first = [result("q001", "yes"), result("q002", "no")]
    second = [result("q001", "yes"), result("q002", "yes")]

    assert unstable([first, second]) == {"q002"}
    assert unstable([first]) == set()
