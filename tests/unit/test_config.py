from pathlib import Path

import pytest
from pydantic import ValidationError

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_default_config_is_valid() -> None:
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)

    assert settings.llm.base_url.startswith("https://")
    assert {"generator", "small"} <= settings.llm.roles.keys()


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

    offenders = [
        f"{path.relative_to(REPO_ROOT)}: {value}"
        for path in (REPO_ROOT / "src").rglob("*.py")
        for value in forbidden
        if value in path.read_text(encoding="utf-8")
    ]

    assert offenders == []
