"""Typed, read-only settings loaded from `configs/` (12-factor: no values in code)."""

import hashlib
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_CONFIG_PATH = Path("configs/default.yaml")
EXPERIMENTS_DIR = Path("configs/experiments")

ReasoningEffort = Literal["none", "low", "medium", "high"]  # "none": Groq's Qwen models only


class _Settings(BaseModel):
    """Base for every settings block: immutable, and unknown keys are an error."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class RoleConfig(_Settings):
    """The model and request parameters for one LLM role (generator, small, judge)."""

    model: str = Field(min_length=1)
    reasoning_effort: ReasoningEffort | None = None
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_completion_tokens: int | None = Field(default=None, gt=0)


class CacheConfig(_Settings):
    """The on-disk LLM response cache."""

    enabled: bool = True
    dir: Path


class LLMConfig(_Settings):
    """The one OpenAI-compatible provider and its roles."""

    base_url: str = Field(min_length=1)
    api_key_env: str = Field(min_length=1)
    timeout_s: float = Field(gt=0)
    max_retries: int = Field(ge=0)
    cache: CacheConfig
    roles: dict[str, RoleConfig] = Field(min_length=1)


class OcrConfig(_Settings):
    """OCR for scanned pages; Tesseract with the corpus language packs (ADR-010)."""

    enabled: bool = True
    engine: Literal["tesseract"] = "tesseract"
    languages: list[str] = Field(min_length=1)


class PageImageConfig(_Settings):
    """Page images for the citation viewer (docs/design.md §8.2, §17.4)."""

    scale: float = Field(gt=0, le=4)
    format: Literal["webp", "jpeg"] = "webp"
    quality: int = Field(ge=1, le=100)


class IngestConfig(_Settings):
    """Fetching and parsing the corpus."""

    sources: Path
    data_dir: Path
    allowed_hosts: list[str] = Field(min_length=1)
    timeout_s: float = Field(gt=0)
    ocr: OcrConfig
    table_mode: Literal["accurate", "fast"] = "accurate"
    page_images: PageImageConfig


class ChunkingConfig(_Settings):
    """How parsed documents are cut into chunks (docs/design.md §8.3, §12.4)."""

    strategy: Literal["fixed", "structure"] = "fixed"  # E0 fixed windows; E1 sections
    max_tokens: int = Field(gt=0)
    overlap_tokens: int = Field(ge=0)  # fixed: between windows; structure: in long sections
    min_tokens: int = Field(default=0, ge=0)  # structure: merge sections while below this
    contextual_headers: bool = False  # E2: a header line, embedded and keyword-indexed
    layout_cleanup: bool = False  # #69: undo false tables and reattach margin notes first
    chunker_version: str = Field(min_length=1)  # bump it when chunking changes

    @model_validator(mode="after")
    def _sizes(self) -> Self:
        if self.overlap_tokens >= self.max_tokens:
            raise ValueError("overlap_tokens must be smaller than max_tokens")
        if self.min_tokens > self.max_tokens:
            raise ValueError("min_tokens must not exceed max_tokens")
        return self

    @property
    def index_version(self) -> str:
        """What chunk rows store and retrieval filters on (§8.4): the cleanup and the
        headers change the chunks, so each gets its own suffix. Several versions share
        one index."""
        return (
            self.chunker_version
            + ("+clean" if self.layout_cleanup else "")
            + ("+ctx" if self.contextual_headers else "")
        )


# A model's commit on Hugging Face. Pinned, so that a later upload can't change what runs.
Revision = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]


class EmbeddingConfig(_Settings):
    """The local embedding model (ADR-004)."""

    model: str = Field(min_length=1)
    revision: Revision | None = None
    dimensions: int = Field(gt=0)
    batch_size: int = Field(gt=0)
    device: str = Field(min_length=1)


class RetrievalConfig(_Settings):
    """How chunks are found for a question."""

    mode: Literal["dense", "hybrid"] = "dense"  # E3: dense + keyword, fused by RRF
    dense_top_k: int = Field(gt=0)  # chunks sent to the generator, whatever the mode
    candidates: int = Field(default=50, gt=0)  # hybrid: depth of each list before fusion
    rrf_k: int = Field(default=60, gt=0)  # RRF's k: higher flattens the rank weights


class RewriteConfig(_Settings):
    """Query rewrite with the small model (§8.5 step 1, E5)."""

    enabled: bool = False
    role: str = Field(min_length=1)
    prompt: Path
    min_words: int = Field(default=4, ge=1)  # shorter questions are keyword queries: no rewrite
    max_queries: int = Field(default=3, gt=0)


class AgentConfig(_Settings):
    """Agentic retrieval (§8.12, E9): a model searches in steps, with tools."""

    enabled: bool = False
    # Which questions use it: all, or the ones the router picks (E10), those that ask for
    # several things. The others use the fixed pipeline's search.
    route: Literal["all", "several"] = "all"
    role: str = Field(min_length=1)
    prompt: Path
    max_tool_calls: int = Field(gt=0)
    retries: int = Field(ge=0)  # turns asked again after the provider rejected a reply
    context_tokens: int = Field(gt=0)  # tool results the model may read, embedding-model tokens
    search_results: int = Field(gt=0)  # passages per search
    excerpt_words: int = Field(gt=0)  # of each passage a search finds
    section_tokens: int = Field(gt=0)  # of a section it reads, or of a list of sections


class RerankConfig(_Settings):
    """The local cross-encoder that reorders retrieved chunks (ADR-004, §8.5 step 5)."""

    enabled: bool = False  # E4
    model: str = Field(min_length=1)
    revision: Revision | None = None
    depth: int = Field(gt=0)  # chunks scored per question; lower it if reranking is slow
    batch_size: int = Field(gt=0)
    max_length: int = Field(gt=0)  # tokens per (question, chunk) pair
    device: str = "cpu"


class ContextConfig(_Settings):
    """How retrieved chunks become the generator's sources (§8.5 step 7)."""

    assemble: bool = False  # #21: merge adjacent chunks, fit the budget, strongest at both ends
    budget_tokens: int = Field(default=6000, gt=0)  # embedding-model tokens of source text


class AbstentionConfig(_Settings):
    """Gate 1 (§8.7): decline before generation when the reranked chunks look weak.
    The thresholds are chosen by the maintainer from the E8 sweep (make sweep)."""

    enabled: bool = False
    # Both on the reranker's own scale: a new model or depth needs a new sweep.
    top_score_min: float = 0.0  # τ₁: the best rerank score
    passage_score_min: float = 0.0  # τ₂
    min_passages: int = Field(default=2, ge=0)  # chunks at τ₂ or above, among those sent


class VerificationConfig(_Settings):
    """Gate 3 (§8.7): a small model checks each (sentence, cited source) pair."""

    enabled: bool = False
    role: str = Field(min_length=1)
    prompt: Path
    max_unsupported: float = Field(default=0.3, ge=0, le=1)  # above this share, abstain


class GenerationConfig(_Settings):
    """How the answer is written."""

    role: str = Field(min_length=1)
    prompt: Path
    system_prompt: Path | None = None  # sent as the system message, apart from the sources
    no_answer: str = Field(min_length=1)  # the exact reply that means "abstained"


class PageStoreConfig(_Settings):
    """Where the citation viewer's page images are (docs/design.md §8.9)."""

    kind: Literal["local", "supabase"] = "local"
    bucket: str = Field(min_length=1)
    url_ttl_s: int = Field(gt=0)  # how long a signed link works
    timeout_s: float = Field(gt=0)


class ApiConfig(_Settings):
    """The HTTP API (docs/design.md §8.8). A deployment sets some of these with
    environment variables, see `api.engine.ENV_OVERRIDES`."""

    pipeline: Path  # the experiment file merged over the defaults: the pipeline that is served
    generation_enabled: bool = True  # false: search-only mode
    request_timeout_s: float = Field(gt=0)
    llm_max_retries: int = Field(ge=0)
    closest_sections: int = Field(gt=0)  # passages shown with a refusal
    pool_size: int = Field(gt=0)  # database connections
    daily_request_limit: int = Field(ge=0)  # generated answers a day; then search-only mode
    rate_limit_ip: str = Field(min_length=1)  # per IP, e.g. "10/minute" (slowapi)
    rate_limit_global: str = Field(min_length=1)  # everyone together
    max_body_bytes: int = Field(gt=0)
    allowed_origins: list[str]  # CORS: the web app's origins
    trusted_proxies: int = Field(default=0, ge=0)  # that append to X-Forwarded-For
    pages: PageStoreConfig


class GoldenConfig(_Settings):
    """The golden dataset and the rules it is checked against (docs/design.md §12.1)."""

    path: Path
    seed_questions: Path
    dataset_version: str = Field(min_length=1)
    size: int = Field(gt=0)
    answerable: int = Field(ge=0)
    test_fraction: float = Field(gt=0, lt=1)
    split_seed: int
    synthetic_cap: float = Field(ge=0, le=1)
    quote_match: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def _answerable_within_size(self) -> Self:
        if self.answerable > self.size:
            raise ValueError("answerable must not exceed size")
        return self


class BootstrapConfig(_Settings):
    """Percentile bootstrap intervals over questions (§12.2)."""

    resamples: int = Field(gt=0)
    confidence: float = Field(gt=0, lt=1)
    seed: int


class RunConfig(_Settings):
    """The eval runner and its report (#13)."""

    retrieval_depth: int = Field(gt=0)
    recall_at: list[int] = Field(min_length=1)
    rank_cutoff: int = Field(gt=0)
    judge_role: str = Field(min_length=1)
    judge_prompt: Path
    partial_credit: float = Field(ge=0, le=1)
    out_dir: Path
    reports_dir: Path
    ablations: Path  # the ablation table, from the reports' JSON summaries
    bootstrap: BootstrapConfig

    @model_validator(mode="after")
    def _cutoffs_within_depth(self) -> Self:
        if max([*self.recall_at, self.rank_cutoff]) > self.retrieval_depth:
            raise ValueError("recall_at and rank_cutoff must not exceed retrieval_depth")
        return self


class GateConfig(_Settings):
    """The CI eval gate (docs/design.md §12.5); its limits are in the thresholds file."""

    thresholds: Path
    out_dir: Path  # git-ignored: smoke.json and the PR comment, smoke.md


class SweepConfig(_Settings):
    """The gate 1 threshold sweep (docs/design.md §8.7, E8): make sweep."""

    step: float = Field(gt=0, lt=1)  # τ₁ and τ₂ move by this share of the score range
    max_false_refusal: float = Field(ge=0, le=1)  # §8.7: candidates keep false refusals here


class CalibrationConfig(_Settings):
    """Judge calibration against hand labels (docs/design.md §12.3)."""

    judge_prompt: Path  # the prompt under calibration; runs switch to it once it meets the target
    sheet: Path  # the labelled answers, JSONL
    report: Path  # the Markdown report, κ per criterion
    target_kappa: float = Field(gt=0, le=1)
    borderline_runs: int = Field(ge=1)  # judge runs on borderline answers, by majority; 1: off
    split_seed: int  # which questions a prompt is drafted from and which it is measured on


class ModesConfig(_Settings):
    """E9: fixed against agentic retrieval on a sample of dev (docs/design.md §12.4)."""

    multi_hop: int = Field(ge=0)  # multi-hop questions, where the agent should win
    other: int = Field(ge=0)  # from the other categories, in proportion
    seed: int
    report: Path


class InjectionConfig(_Settings):
    """The prompt-injection test set (docs/design.md §14.2)."""

    cases: Path
    corpus: Path  # parsed documents the cases are asked about
    documents: list[str] = Field(min_length=1)


class EvalsConfig(_Settings):
    """Evaluation datasets, the runner, the CI gate and judge calibration."""

    golden: GoldenConfig
    run: RunConfig
    gate: GateConfig
    calibration: CalibrationConfig
    modes: ModesConfig
    sweep: SweepConfig
    injection: InjectionConfig


class Settings(_Settings):
    """All settings in a config file."""

    description: str | None = None  # an experiment's change, for the ablation table (§12.4)
    llm: LLMConfig
    ingest: IngestConfig
    chunking: ChunkingConfig
    embedding: EmbeddingConfig
    retrieval: RetrievalConfig
    rewrite: RewriteConfig
    agent: AgentConfig
    rerank: RerankConfig
    context: ContextConfig
    abstention: AbstentionConfig
    generation: GenerationConfig
    verification: VerificationConfig
    api: ApiConfig
    evals: EvalsConfig

    @model_validator(mode="after")
    def _generation_role_exists(self) -> Self:
        if self.generation.role not in self.llm.roles:
            raise ValueError(f"generation.role {self.generation.role!r} is not in llm.roles")
        if self.rewrite.role not in self.llm.roles:
            raise ValueError(f"rewrite.role {self.rewrite.role!r} is not in llm.roles")
        if self.verification.role not in self.llm.roles:
            raise ValueError(f"verification.role {self.verification.role!r} is not in llm.roles")
        if self.abstention.enabled and not self.rerank.enabled:
            raise ValueError("abstention (gate 1) reads rerank scores: enable rerank too")
        if self.evals.run.judge_role not in self.llm.roles:
            raise ValueError(
                f"evals.run.judge_role {self.evals.run.judge_role!r} is not in llm.roles"
            )
        return self


def load_settings(path: Path = DEFAULT_CONFIG_PATH, experiment: Path | None = None) -> Settings:
    """Read and validate a YAML config file, with an experiment file merged over it."""
    data = _read_yaml(path)
    if experiment is not None:
        data = merge(data, _read_yaml(experiment))
    return Settings.model_validate(data)


def config_hash(settings: Settings) -> str:
    """Identifies the exact settings an answer or an eval run was made with."""
    return hashlib.sha256(settings.model_dump_json().encode()).hexdigest()


def experiment_path(name: str, root: Path = Path()) -> Path:
    """`E0` → `configs/experiments/E0.yaml`."""
    return root / EXPERIMENTS_DIR / f"{name}.yaml"


def merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Merge nested mappings: values in `override` win, mappings merge key by key."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as config_file:
        data = yaml.safe_load(config_file)
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a mapping")
    return data
