from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel, ValidationError

from verity_rag.config import (
    DEFAULT_CONFIG_PATH,
    AbstentionConfig,
    ChunkingConfig,
    ContextConfig,
    RerankConfig,
    RetrievalConfig,
    RewriteConfig,
    VerificationConfig,
    experiment_path,
    load_settings,
    merge,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_default_config_is_valid() -> None:
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)

    assert settings.llm.base_url.startswith("https://")
    assert {"generator", "small", "judge"} <= settings.llm.roles.keys()


def test_unknown_keys_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(
        "llm:\n  base_url: https://x\n  api_key_env: K\n  timeout_s: 1\n  max_retries: 0\n"
        "  cache: {dir: c}\n  roles: {g: {model: m, colour: red}}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="colour"):
        load_settings(path)


def test_invalid_reasoning_effort_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(
        "llm:\n  base_url: https://x\n  api_key_env: K\n  timeout_s: 1\n  max_retries: 0\n"
        "  cache: {dir: c}\n  roles: {g: {model: m, reasoning_effort: extreme}}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="reasoning_effort"):
        load_settings(path)


def test_no_provider_url_or_model_id_in_source_code() -> None:
    """Acceptance criterion of #9: these values live in configs/ only."""
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)
    forbidden = {settings.llm.base_url, "groq.com"}
    forbidden |= {role.model for role in settings.llm.roles.values()}
    forbidden.add(settings.embedding.model)

    offenders = [
        f"{path.relative_to(REPO_ROOT)}: {value}"
        for path in (REPO_ROOT / "src").rglob("*.py")
        for value in forbidden
        if value in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_e0_experiment_pins_the_baseline() -> None:
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH, experiment_path("E0", REPO_ROOT))

    assert settings.chunking.strategy == "fixed"
    assert settings.chunking.max_tokens == 512
    assert settings.chunking.overlap_tokens == 0
    assert settings.retrieval.mode == "dense"
    assert settings.embedding.model == "BAAI/bge-m3"
    assert settings.embedding.dimensions == 1024  # the vector(1024) column
    assert (REPO_ROOT / settings.generation.prompt).is_file()


def test_e0_spells_out_every_pipeline_setting() -> None:
    with experiment_path("E0", REPO_ROOT).open(encoding="utf-8") as e0_file:
        e0 = yaml.safe_load(e0_file)

    assert set(e0) == {
        "description",
        "chunking",
        "embedding",
        "retrieval",
        "rewrite",
        "rerank",
        "context",
        "abstention",
        "generation",
        "verification",
    }
    sections: dict[str, type[BaseModel]] = {
        "chunking": ChunkingConfig,
        "retrieval": RetrievalConfig,
        "rewrite": RewriteConfig,
        "rerank": RerankConfig,
        "context": ContextConfig,
        "abstention": AbstentionConfig,
        "verification": VerificationConfig,
    }
    for section, config in sections.items():
        assert e0[section].keys() == config.model_fields.keys(), section


def test_merge_overrides_nested_values_only() -> None:
    base = {"a": {"x": 1, "y": 2}, "b": 3}

    assert merge(base, {"a": {"y": 5}}) == {"a": {"x": 1, "y": 5}, "b": 3}
    assert base == {"a": {"x": 1, "y": 2}, "b": 3}


def test_generation_role_must_exist(tmp_path: Path) -> None:
    override = tmp_path / "bad.yaml"
    override.write_text("generation: {role: narrator}\n", encoding="utf-8")

    with pytest.raises(ValidationError, match="narrator"):
        load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH, override)


def test_judge_runs_without_reasoning() -> None:
    # One reasoning judge call can use the free plan's 1,000 output tokens a minute (ADR-011).
    assert load_settings().llm.roles["judge"].reasoning_effort == "none"


def test_generator_has_a_token_limit() -> None:
    # Set from the E0 baseline, where the largest answer used 641 tokens (docs/error-analysis.md).
    assert load_settings().llm.roles["generator"].max_completion_tokens == 4096


def test_judge_is_not_the_generator_model() -> None:
    roles = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH).llm.roles

    assert roles["judge"].model != roles["generator"].model


def test_eval_cutoffs_must_fit_the_retrieval_depth(tmp_path: Path) -> None:
    override = tmp_path / "deep.yaml"
    override.write_text("evals: {run: {retrieval_depth: 5}}\n", encoding="utf-8")

    with pytest.raises(ValidationError, match="retrieval_depth"):
        load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH, override)


def test_the_judge_role_must_exist(tmp_path: Path) -> None:
    override = tmp_path / "judge.yaml"
    override.write_text("evals: {run: {judge_role: oracle}}\n", encoding="utf-8")

    with pytest.raises(ValidationError, match="oracle"):
        load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH, override)


def test_every_local_model_is_pinned_to_its_own_commit() -> None:
    """An experiment that changes a model but not its revision would load the wrong commit."""
    commits: dict[str, set[str | None]] = {}
    for path in [None, *sorted((REPO_ROOT / "configs/experiments").glob("*.yaml"))]:
        settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH, path)
        for config in (settings.embedding, settings.rerank):
            commits.setdefault(config.model, set()).add(config.revision)
    assert all(len(found) == 1 and None not in found for found in commits.values()), commits
    assert len({commit for found in commits.values() for commit in found}) == len(commits)
