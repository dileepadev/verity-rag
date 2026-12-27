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
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from verity_rag.config import Settings, config_hash
from verity_rag.evals.golden import GoldenRecord
from verity_rag.evals.judge import CompletionClient, Judgement, judge_abstention, judge_answer
from verity_rag.evals.metrics import Verdict, evidence_hits
from verity_rag.generation.pipeline import respond
from verity_rag.llm import Completion
from verity_rag.llm.client import TruncatedOutputError
from verity_rag.retrieval.agent import Search
from verity_rag.retrieval.dense import RetrievedChunk
from verity_rag.retrieval.find import Found

logger = logging.getLogger(__name__)

RESULTS_FILE = "results.jsonl"
META_FILE = "run.json"

Retriever = Callable[[str, int], Found]
TokenCounter = Callable[[str], int]


def approx_tokens(text: str) -> int:
    """About four characters a token: for tests; runs count with the embedding model."""
    return len(text) // 4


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
    rerank_score: float | None = None  # E4 on: the gate 1 sweep reads it (E8)


class CitationRecord(BaseModel):
    """One (sentence, cited source) pair of an answer and the judge's decision on it."""

    sentence: str
    label: str  # "S2": the source's position in the generator's context
    supported: Literal["yes", "no"] | None  # None: the judge gave no decision


class CheckRecord(BaseModel):
    """One (sentence, cited source) pair and the verifier's decision (gate 3)."""

    sentence: str
    label: str
    check: Literal["supported", "partial", "unsupported"] | None


class AgentRecord(BaseModel):
    """What agentic retrieval did for one question; its time is in `retrieval_seconds`."""

    model: str | None  # None: its first call failed
    tools: list[str]  # the tools it ran, in order
    turns: int  # LLM calls
    cached: bool  # every call came from the cache
    input_tokens: int
    output_tokens: int
    declined: bool  # it found that nothing answers the question
    rejected: int = 0  # replies the provider rejected, such as an invalid tool call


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
    sources: list[str] = Field(default_factory=list)  # chunk ids of S1, S2, ...; "a+b" merged
    gate: Literal["retrieval", "model", "verifier"] | None = None  # the gate that declined
    draft: str | None = None  # the answer gate 3 replaced
    checks: list[CheckRecord] = Field(default_factory=list)
    verifier: CallRecord | None = None  # its time is counted in the generator's seconds
    agent: AgentRecord | None = None  # agentic retrieval (E9)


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
    repeat: int = 1  # which of several runs with the same inputs (E9)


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
    repeat: int = 1,
) -> RunMeta:
    """The run's metadata; its ID hashes every input, so changing one starts a new run."""
    run_config = settings.evals.run
    used = [settings.generation.prompt, run_config.judge_prompt]
    used += [settings.generation.system_prompt] if settings.generation.system_prompt else []
    used += [settings.rewrite.prompt] if settings.rewrite.enabled else []
    used += [settings.verification.prompt] if settings.verification.enabled else []
    used += [settings.agent.prompt] if settings.agent.enabled else []
    prompts = {str(path): sha256_file(root / path) for path in used}
    settings_hash = config_hash(settings)
    dataset_hash = sha256_file(dataset)
    sha, dirty = git
    inputs = "|".join(
        [
            sha,
            str(dirty),
            settings_hash,
            *sorted(prompts.values()),
            dataset_hash,
            *sorted(smoke_ids),
            f"retrieval_only={retrieval_only}",
            f"repeat={repeat}",
        ]
    )
    inputs_hash = hashlib.sha256(inputs.encode()).hexdigest()
    commit = sha[:7] + ("-dirty" if dirty else "")
    mode = "-retrieval" if retrieval_only else ""
    again = f"-r{repeat}" if repeat > 1 else ""
    run_id = f"{experiment or 'default'}-{split}{mode}{again}-{commit}-{inputs_hash[:8]}"
    roles = {settings.generation.role, run_config.judge_role}
    roles |= {settings.rewrite.role} if settings.rewrite.enabled else set()
    roles |= {settings.verification.role} if settings.verification.enabled else set()
    roles |= {settings.agent.role} if settings.agent.enabled else set()
    return RunMeta(
        run_id=run_id,
        experiment=experiment,
        split=split,
        started_at=datetime.now(UTC).isoformat(timespec="seconds"),
        git_sha=sha,
        git_dirty=dirty,
        inputs_hash=inputs_hash,
        config_hash=settings_hash,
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
        repeat=repeat,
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
    count_tokens: TokenCounter = approx_tokens,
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
            result = evaluate_question(
                record, settings, root, retrieve, client, answer, count_tokens
            )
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
    count_tokens: TokenCounter = approx_tokens,
) -> QuestionResult:
    """Retrieve, then (if `answer`) generate from the top chunks and judge one question."""
    run_config = settings.evals.run
    question = record.question or ""
    started = time.perf_counter()
    found = retrieve(question, run_config.retrieval_depth)
    chunks = found.chunks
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
            rerank_score=chunk.rerank_score,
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
    generated = _respond(client, settings, question, chunks, count_tokens, root)
    answer_text, abstained = generated.text, generated.abstained
    generation_error, generator = generated.error, generated.generator
    started = time.perf_counter()
    judgement = _judge(
        client,
        settings,
        root,
        record,
        answer_text,
        generated.sources,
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
        sources=[chunk.chunk_id for chunk in generated.sources],
        gate=generated.gate,
        draft=generated.draft,
        checks=generated.checks,
        verifier=generated.verifier,
        agent=_agent_record(found.search),
    )


@dataclass(frozen=True, slots=True)
class _Generated:
    text: str
    abstained: bool
    error: str | None
    sources: list[RetrievedChunk]
    generator: CallRecord | None
    gate: Literal["retrieval", "model", "verifier"] | None = None
    draft: str | None = None
    checks: list[CheckRecord] = field(default_factory=list)
    verifier: CallRecord | None = None


def _respond(
    client: CompletionClient,
    settings: Settings,
    question: str,
    chunks: Sequence[RetrievedChunk],
    count_tokens: TokenCounter,
    root: Path,
) -> _Generated:
    started = time.perf_counter()
    try:
        response = respond(client, settings, question, chunks, count_tokens, root)
    except TruncatedOutputError as error:
        top = list(chunks[: settings.retrieval.dense_top_k])
        return _Generated(error.text, False, str(error), top, None)
    seconds = time.perf_counter() - started
    verification = response.verification
    completion = response.answer.completion if response.answer else None
    return _Generated(
        text=response.text,
        abstained=response.abstained,
        error=None,
        sources=response.sources,
        generator=_call_record(completion, seconds),
        gate=response.gate,
        draft=response.draft,
        checks=[
            CheckRecord(sentence=pair.sentence, label=pair.label, check=check)
            for pair, check in zip(verification.pairs, verification.checks, strict=True)
        ]
        if verification
        else [],
        verifier=_call_record(verification.completion, 0.0) if verification else None,
    )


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


def _agent_record(search: Search | None) -> AgentRecord | None:
    if search is None:
        return None
    calls = search.completions
    usages = [call.usage for call in calls if call.usage]
    return AgentRecord(
        model=calls[0].model if calls else None,
        tools=search.tools,
        turns=len(calls),
        cached=all(call.cached for call in calls),
        input_tokens=sum(usage.input_tokens for usage in usages),
        output_tokens=sum(usage.output_tokens for usage in usages),
        declined=search.declined,
        rejected=search.rejected,
    )
