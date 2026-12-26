from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from openai.types.chat import ChatCompletionMessageParam

from verity_rag.config import DEFAULT_CONFIG_PATH, Settings, load_settings
from verity_rag.evals.golden import Evidence, GoldenRecord
from verity_rag.evals.run import (
    RESULTS_FILE,
    build_meta,
    done_ids,
    load_meta,
    load_results,
    run_eval,
)
from verity_rag.llm import Completion, Usage
from verity_rag.llm.client import TruncatedOutputError
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.find import Found

REPO_ROOT = Path(__file__).resolve().parents[3]
GIT = ("a1b2c3d4e5f6", False)


class FakeClient:
    """Answers the generator with `answers[question]` and the judge with `yes`."""

    def __init__(self, answers: dict[str, str], judge: str = '{"correct": "yes"}') -> None:
        self.answers = answers
        self.judge = judge
        self.roles: list[str] = []

    def complete(self, role: str, messages: Sequence[ChatCompletionMessageParam]) -> Completion:
        self.roles.append(role)
        prompt = str(messages[0]["content"])
        if role == "judge":
            return Completion(role, "judge-model", self.judge, "stop", Usage(50, 10), False)
        answer = next(text for question, text in self.answers.items() if question in prompt)
        if answer == "TRUNCATED":
            raise TruncatedOutputError("Ten da", Usage(900, 4096))
        return Completion(role, "gen-model", answer, "stop", Usage(900, 40, 30), False)


def retrieve(question: str, depth: int) -> Found:
    chunks = [
        RetrievedChunk(f"c{n}", "shop-act", "Shop Act", None, n, n, f"filler {n}", 0.1 * n)
        for n in range(1, 13)
    ]
    chunks[2] = RetrievedChunk("c3", "shop-act", "Shop Act", None, 3, 3, "ten days of leave", 0.3)
    return Found(chunks[:depth])


def record(item_id: str, question: str, answerable: bool = True, **fields: Any) -> GoldenRecord:
    values: dict[str, Any] = {
        "id": item_id,
        "question": question,
        "category": "factoid" if answerable else "unanswerable",
        "answerable": answerable,
        "gold_answer": "Ten days." if answerable else None,
        "evidence": [Evidence(document="shop-act", page=3, quote="ten days of leave")]
        if answerable
        else [],
        "difficulty": "easy",
        "source": "human",
        "split": "dev",
        "dataset_version": "v0",
    }
    return GoldenRecord.model_validate(values | fields)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    base = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)
    run = base.evals.run.model_copy(update={"out_dir": tmp_path / "out"})
    return base.model_copy(update={"evals": base.evals.model_copy(update={"run": run})})


@pytest.fixture
def dataset(tmp_path: Path) -> Path:
    path = tmp_path / "golden.jsonl"
    path.write_text("{}\n", encoding="utf-8")
    return path


def meta_for(settings: Settings, dataset: Path, records: Sequence[GoldenRecord]) -> Any:
    return build_meta(settings, REPO_ROOT, "E0", "dev", dataset, records, GIT)


def test_a_run_records_retrieval_answer_and_verdict(settings: Settings, dataset: Path) -> None:
    records = [record("q001", "How many leave days?")]
    client = FakeClient({"How many leave days?": "Ten days [S1]."})

    run_dir = run_eval(
        records, settings, REPO_ROOT, meta_for(settings, dataset, records), retrieve, client
    )

    [result] = load_results(run_dir)
    assert len(result.retrieved) == 12  # depth 50, but only 12 chunks exist
    assert result.retrieved[2].hits == [0]
    assert result.answer == "Ten days [S1]."
    assert not result.abstained
    assert result.verdict == "yes"
    assert result.generator is not None and result.generator.input_tokens == 900
    assert client.roles == ["generator", "judge"]
    roles = settings.llm.roles
    assert load_meta(run_dir).models == {
        "generator": roles["generator"].model,
        "judge": roles["judge"].model,
    }


def test_a_stopped_run_resumes_without_repeating_questions(
    settings: Settings, dataset: Path
) -> None:
    records = [record("q001", "First?"), record("q002", "Second?")]
    client = FakeClient({"First?": "One [S1].", "Second?": "Two [S1]."})
    meta = meta_for(settings, dataset, records)

    run_dir = run_eval(records[:1], settings, REPO_ROOT, meta, retrieve, client)
    run_eval(records, settings, REPO_ROOT, meta, retrieve, client)

    assert [r.id for r in load_results(run_dir)] == ["q001", "q002"]
    assert client.roles.count("generator") == 2
    assert done_ids(run_dir) == {"q001", "q002"}


def test_questions_with_no_answer_are_scored_without_the_judge(
    settings: Settings, dataset: Path
) -> None:
    records = [record("q001", "Declined?", answerable=False), record("q002", "Answered?", False)]
    client = FakeClient({"Declined?": "NO_ANSWER", "Answered?": "Ten days [S1]."})

    run_dir = run_eval(
        records, settings, REPO_ROOT, meta_for(settings, dataset, records), retrieve, client
    )

    verdicts = {r.id: (r.abstained, r.verdict) for r in load_results(run_dir)}
    assert verdicts == {"q001": (True, "yes"), "q002": (False, "no")}
    assert "judge" not in client.roles


def test_a_refusal_or_a_cut_off_answer_is_wrong_without_the_judge(
    settings: Settings, dataset: Path
) -> None:
    records = [record("q001", "Refused?"), record("q002", "Cut off?")]
    client = FakeClient({"Refused?": "NO_ANSWER", "Cut off?": "TRUNCATED"})

    run_dir = run_eval(
        records, settings, REPO_ROOT, meta_for(settings, dataset, records), retrieve, client
    )

    refused, cut = load_results(run_dir)
    assert (refused.abstained, refused.verdict) == (True, "no")
    assert cut.verdict == "no"
    assert cut.generation_error is not None
    assert cut.generator is None
    assert "judge" not in client.roles


def test_an_unreadable_judge_reply_leaves_no_verdict(settings: Settings, dataset: Path) -> None:
    records = [record("q001", "Odd?")]
    client = FakeClient({"Odd?": "Ten days [S1]."}, judge="looks fine")

    run_dir = run_eval(
        records, settings, REPO_ROOT, meta_for(settings, dataset, records), retrieve, client
    )

    [result] = load_results(run_dir)
    assert result.verdict is None
    assert result.judge_error is not None


def test_the_run_id_changes_with_its_inputs(settings: Settings, tmp_path: Path) -> None:
    records = [record("q001", "Q?")]
    dataset = tmp_path / "a.jsonl"
    dataset.write_text("a\n", encoding="utf-8")
    first = build_meta(settings, REPO_ROOT, "E0", "dev", dataset, records, GIT)
    same = build_meta(settings, REPO_ROOT, "E0", "dev", dataset, records, GIT)
    dataset.write_text("b\n", encoding="utf-8")
    changed = build_meta(settings, REPO_ROOT, "E0", "dev", dataset, records, GIT)
    dirty = build_meta(settings, REPO_ROOT, "E0", "dev", dataset, records, ("a1b2c3d", True))

    assert first.run_id == same.run_id
    assert first.run_id.startswith("E0-dev-a1b2c3d-")
    assert changed.run_id != first.run_id
    assert "-dirty-" in dirty.run_id


def test_results_are_written_one_line_per_question(settings: Settings, dataset: Path) -> None:
    records = [record("q001", "A?"), record("q002", "B?")]
    client = FakeClient({"A?": "One [S1].", "B?": "Two [S1]."})

    run_dir = run_eval(
        records, settings, REPO_ROOT, meta_for(settings, dataset, records), retrieve, client
    )

    assert len((run_dir / RESULTS_FILE).read_text(encoding="utf-8").splitlines()) == 2


def test_a_smoke_run_answers_only_the_sample(settings: Settings, dataset: Path) -> None:
    records = [record("q001", "First?"), record("q002", "Second?")]
    client = FakeClient({"First?": "One [S1].", "Second?": "Two [S1]."})
    meta = build_meta(settings, REPO_ROOT, None, "smoke", dataset, records, GIT, {"q002"})

    run_dir = run_eval(records, settings, REPO_ROOT, meta, retrieve, client, {"q002"})

    first, second = load_results(run_dir)
    assert not first.generated and first.answer == "" and first.verdict is None
    assert first.retrieved[2].hits == [0]  # retrieval is still scored
    assert second.generated and second.verdict == "yes"
    assert client.roles == ["generator", "judge"]
    assert load_meta(run_dir).smoke_ids == ["q002"]


def test_the_smoke_sample_is_part_of_the_run_id(settings: Settings, dataset: Path) -> None:
    records = [record("q001", "First?"), record("q002", "Second?")]

    one = build_meta(settings, REPO_ROOT, None, "smoke", dataset, records, GIT, {"q001"})
    two = build_meta(settings, REPO_ROOT, None, "smoke", dataset, records, GIT, {"q002"})

    assert one.run_id != two.run_id


def test_a_retrieval_only_run_has_its_own_run_id(settings: Settings, dataset: Path) -> None:
    records = [record("q001", "First?")]

    full = build_meta(settings, REPO_ROOT, "E1", "dev", dataset, records, GIT)
    retrieval = build_meta(settings, REPO_ROOT, "E1", "dev", dataset, records, GIT, (), True)

    assert retrieval.retrieval_only and not full.retrieval_only
    assert retrieval.run_id.startswith("E1-dev-retrieval-")
    assert retrieval.inputs_hash != full.inputs_hash
