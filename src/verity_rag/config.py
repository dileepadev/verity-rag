"""Typed, read-only settings loaded from `configs/` (12-factor: no values in code)."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

DEFAULT_CONFIG_PATH = Path("configs/default.yaml")

ReasoningEffort = Literal["low", "medium", "high"]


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


class Settings(_Settings):
    """All settings in a config file."""

    llm: LLMConfig
    ingest: IngestConfig


def load_settings(path: Path = DEFAULT_CONFIG_PATH) -> Settings:
    """Read and validate a YAML config file."""
    with path.open(encoding="utf-8") as config_file:
        data = yaml.safe_load(config_file)
    return Settings.model_validate(data)
