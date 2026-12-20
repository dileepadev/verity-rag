"""The eval runner (`make eval SPLIT=dev`): retrieve, generate and judge each question.

A smoke run (`make smoke`) retrieves for every dev question but generates and
judges only the smoke sample (docs/design.md §12.5), so retrieval metrics cost
no LLM calls.

Each question's result is appended to `results.jsonl` in the run's folder as soon
as it is done, so a stopped run resumes where it stopped. The run's identity is
its inputs (code, config, prompts, dataset): the same inputs resume the same run.
"""

import hashlib
import logging
import subprocess
import time
from collections.abc import Callable, Collection, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from verity_rag.config import Settings
from verity_rag.evals.golden import GoldenRecord
from verity_rag.evals.judge import CompletionClient, Judgement, judge_abstention, judge_answer
from verity_rag.evals.metrics import Verdict, evidence_hits
from verity_rag.generation.generator import generate
from verity_rag.llm import Completion
from verity_rag.llm.client import TruncatedOutputError
from verity_rag.retrieval.dense import RetrievedChunk

logger = logging.getLogger(__name__)

RESULTS_FILE = "results.jsonl"
META_FILE = "run.json"

Retriever = Callable[[str, int], list[RetrievedChunk]]


class CallRecord(BaseModel):
    """One LLM call: its model, whether the cache answered it, its tokens and time."""

    model: str
    cached: bool
    input_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    seconds: float


class RetrievedRecord(BaseModel):
    """One ranked chunk and the gold evidence items it contains."""

    chunk_id: str
    source_id: str
    page_start: int
    page_end: int
    distance: float | None  # None: found by keyword search only
    hits: list[int]


class CitationRecord(BaseModel):
    """One (sentence, cited source) pair of an answer and the judge's decision on it."""

    sentence: str
    label: str  # "S2": the source's position in the generator's context
    supported: Literal["yes", "no"] | None  # None: the judge gave no decision


class QuestionResult(BaseModel):
    """Everything the report needs about one question."""

    id: str
    generated: bool = True  # False: retrieval only (a smoke run's non-sample question)
    category: str | None
    answerable: bool
    evidence_count: int
    retrieved: list[RetrievedRecord]
    retrieval_seconds: float
    answer: str
    abstained: bool
    generation_error: str | None
    generator: CallRecord | None
    verdict: Verdict | None
    judge_notes: str
    judge_error: str | None
    judge: CallRecord | None
    faithful: Literal["yes", "no"] | None = None  # judge v2 on
    citations: list[CitationRecord] = Field(default_factory=list)


class RunMeta(BaseModel):
    """What a run measured, so its numbers can be reproduced."""

    run_id: str
    experiment: str | None
    split: str
    started_at: str
    git_sha: str
    git_dirty: bool
    inputs_hash: str
    config_hash: str
    prompt_hashes: dict[str, str]
    dataset_path: str
    dataset_version: str
    dataset_sha256: str
    models: dict[str, str]
    embedding_model: str
    chunker_version: str
    retrieval_depth: int
    generator_top_k: int
    question_count: int
    smoke_ids: list[str] = Field(default_factory=list)  # a smoke run: the answered questions
    retrieval_only: bool = False  # no answers at all: retrieval metrics without LLM calls
    description: str | None = None  # the experiment's change (configs/experiments/)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_state(root: Path) -> tuple[str, bool]:
    """The commit SHA and whether tracked files have uncommitted changes."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()

    return git("rev-parse", "HEAD"), bool(git("status", "--porcelain", "--untracked-files=no"))


def build_meta(
    settings: Settings,
    root: Path,
    experiment: str | None,
    split: str,
    dataset: Path,
    records: Sequence[GoldenRecord],
    git: tuple[str, bool],
    smoke_ids: Collection[str] = (),
    retrieval_only: bool = False,
) -> RunMeta:
    """The run's metadata; its ID hashes every input, so changing one starts a new run."""
    run_config = settings.evals.run
    prompts = {
        str(path): sha256_file(root / path)
        for path in (settings.generation.prompt, run_config.judge_prompt)
    }
    config_hash = hashlib.sha256(settings.model_dump_json().encode()).hexdigest()
    dataset_hash = sha256_file(dataset)
    sha, dirty = git
    inputs = "|".join(
        [
            sha,
            str(dirty),
            config_hash,
            *sorted(prompts.values()),
            dataset_hash,
            *sorted(smoke_ids),
            f"retrieval_only={retrieval_only}",
        ]
    )
    inputs_hash = hashlib.sha256(inputs.encode()).hexdigest()
    commit = sha[:7] + ("-dirty" if dirty else "")
    mode = "-retrieval" if retrieval_only else ""
    run_id = f"{experiment or 'default'}-{split}{mode}-{commit}-{inputs_hash[:8]}"
    roles = {settings.generation.role, run_config.judge_role}
    return RunMeta(
        run_id=run_id,
        experiment=experiment,
        split=split,
        started_at=datetime.now(UTC).isoformat(timespec="seconds"),
        git_sha=sha,
        git_dirty=dirty,
        inputs_hash=inputs_hash,
        config_hash=config_hash,
        prompt_hashes=prompts,
        dataset_path=str(dataset.relative_to(root) if dataset.is_relative_to(root) else dataset),
        dataset_version=records[0].dataset_version if records else "",
        dataset_sha256=dataset_hash,
        models={role: settings.llm.roles[role].model for role in sorted(roles)},
        embedding_model=settings.embedding.model,
        chunker_version=settings.chunking.index_version,
        retrieval_depth=run_config.retrieval_depth,
        generator_top_k=settings.retrieval.dense_top_k,
        question_count=len(records),
        smoke_ids=sorted(smoke_ids),
        retrieval_only=retrieval_only,
        description=settings.description,
    )


def done_ids(run_dir: Path) -> set[str]:
    """IDs of the questions this run already finished."""
    path = run_dir / RESULTS_FILE
    if not path.is_file():
        return set()
    return {
        QuestionResult.model_validate_json(line).id
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def load_results(run_dir: Path) -> list[QuestionResult]:
    path = run_dir / RESULTS_FILE
    return [
        QuestionResult.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_meta(run_dir: Path) -> RunMeta:
    return RunMeta.model_validate_json((run_dir / META_FILE).read_text(encoding="utf-8"))


def run_eval(
    records: Sequence[GoldenRecord],
    settings: Settings,
    root: Path,
    meta: RunMeta,
    retrieve: Retriever,
    client: CompletionClient,
    generate_ids: Collection[str] | None = None,
) -> Path:
    """Evaluate every record not yet done in this run; return the run's folder.

    With `generate_ids`, only those questions get an answer and a verdict; the
    rest are retrieval only."""
    run_dir = root / settings.evals.run.out_dir / meta.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    meta_path = run_dir / META_FILE
    if not meta_path.exists():
        meta_path.write_text(meta.model_dump_json(indent=2) + "\n", encoding="utf-8")
    finished = done_ids(run_dir)
    todo = [record for record in records if record.id not in finished]
    logger.info("Run %s: %d done, %d to go", meta.run_id, len(finished), len(todo))
    with (run_dir / RESULTS_FILE).open("a", encoding="utf-8") as results:
        for position, record in enumerate(todo, start=1):
            answer = generate_ids is None or record.id in generate_ids
            result = evaluate_question(record, settings, root, retrieve, client, answer)
            results.write(result.model_dump_json() + "\n")
            results.flush()
            outcome = result.verdict or ("no verdict" if answer else "retrieval only")
            logger.info("%d/%d %s: %s", position, len(todo), record.id, outcome)
    return run_dir


def evaluate_question(
    record: GoldenRecord,
    settings: Settings,
    root: Path,
    retrieve: Retriever,
    client: CompletionClient,
    answer: bool = True,
) -> QuestionResult:
    """Retrieve, then (if `answer`) generate from the top chunks and judge one question."""
    run_config = settings.evals.run
    question = record.question or ""
    started = time.perf_counter()
    chunks = retrieve(question, run_config.retrieval_depth)
    retrieval_seconds = time.perf_counter() - started
    threshold = settings.evals.golden.quote_match
    retrieved = [
        RetrievedRecord(
            chunk_id=chunk.chunk_id,
            source_id=chunk.source_id,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            distance=chunk.distance,
            hits=evidence_hits(chunk, record.evidence, threshold),
        )
        for chunk in chunks
    ]
    if not answer:
        return QuestionResult(
            id=record.id,
            generated=False,
            category=record.category,
            answerable=bool(record.answerable),
            evidence_count=len(record.evidence),
            retrieved=retrieved,
            retrieval_seconds=retrieval_seconds,
            answer="",
            abstained=False,
            generation_error=None,
            generator=None,
            verdict=None,
            judge_notes="",
            judge_error=None,
            judge=None,
        )
    answer_text, abstained, generation_error, generator = _generate(
        client, settings, question, chunks[: settings.retrieval.dense_top_k], root
    )
    started = time.perf_counter()
    sources = chunks[: settings.retrieval.dense_top_k]
    judgement = _judge(
        client,
        settings,
        root,
        record,
        answer_text,
        sources,
        abstained,
        generation_error is not None,
    )
    judge_seconds = time.perf_counter() - started
    return QuestionResult(
        id=record.id,
        category=record.category,
        answerable=bool(record.answerable),
        evidence_count=len(record.evidence),
        retrieved=retrieved,
        retrieval_seconds=retrieval_seconds,
        answer=answer_text,
        abstained=abstained,
        generation_error=generation_error,
        generator=generator,
        verdict=judgement.verdict,
        judge_notes=judgement.notes,
        judge_error=judgement.error,
        judge=_call_record(judgement.completion, judge_seconds),
        faithful=judgement.faithful,
        citations=[
            CitationRecord(sentence=pair.sentence, label=pair.label, supported=supported)
            for pair, supported in zip(judgement.pairs, judgement.supported, strict=True)
        ],
    )


def _generate(
    client: CompletionClient,
    settings: Settings,
    question: str,
    chunks: Sequence[RetrievedChunk],
    root: Path,
) -> tuple[str, bool, str | None, CallRecord | None]:
    started = time.perf_counter()
    try:
        answer = generate(client, settings.generation, question, chunks, root)
    except TruncatedOutputError as error:
        return error.text, False, str(error), None
    seconds = time.perf_counter() - started
    return answer.text, answer.abstained, None, _call_record(answer.completion, seconds)


def _judge(
    client: CompletionClient,
    settings: Settings,
    root: Path,
    record: GoldenRecord,
    answer: str,
    sources: Sequence[RetrievedChunk],
    abstained: bool,
    failed: bool,
) -> Judgement:
    if not record.answerable:
        return judge_abstention(abstained)
    if failed:
        return Judgement("no", "the answer was cut off at the token limit", None)
    if abstained:
        return Judgement("no", "declined a question that has an answer", None)
    run_config = settings.evals.run
    return judge_answer(
        client,
        run_config.judge_role,
        root / run_config.judge_prompt,
        record.question or "",
        record.gold_answer or "",
        answer,
        sources,
    )


def _call_record(completion: Completion | None, seconds: float) -> CallRecord | None:
    if completion is None:
        return None
    usage = completion.usage
    return CallRecord(
        model=completion.model,
        cached=completion.cached,
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
        reasoning_tokens=usage.reasoning_tokens if usage else None,
        seconds=seconds,
    )
