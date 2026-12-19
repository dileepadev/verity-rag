"""The golden dataset: its record format, its checks, and a blank template (design §12.1, App. A).

The golden set is human-labelled data (AGENTS.md). This module only reads and
checks the labels, and writes a blank template with every label field empty.
"""

import json
import random
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from verity_rag.config import GoldenConfig

Category = Literal[
    "factoid",
    "paraphrase",
    "multi_hop",
    "table_lookup",
    "numeric_conditional",
    "temporal",
    "unanswerable",
    "false_premise",
    "out_of_scope",
    "multilingual",
]  # docs/design.md §4.3
Difficulty = Literal["easy", "medium", "hard"]
# The corpus can't answer these: the only correct reply is to decline (docs/labeling-guide.md).
_NOT_ANSWERABLE: tuple[Category, ...] = ("unanswerable", "out_of_scope")
Source = Literal["human", "faq-paraphrase", "forum-paraphrase", "synthetic", "production"]
Split = Literal["dev", "test"]


class Evidence(BaseModel):
    """Where the answer is: a source ID, a PDF page (from 1) and an exact quote."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    document: str = Field(min_length=1)
    page: int = Field(ge=1)
    quote: str = Field(min_length=1)


class GoldenRecord(BaseModel):
    """One line of `golden_v0.jsonl`. Label fields are None in a blank template."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^q\d{3,}$")
    question: str | None = None
    category: Category | None = None
    answerable: bool | None = None
    gold_answer: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    difficulty: Difficulty | None = None
    source: Source | None = None
    source_url: str | None = None
    split: Split
    dataset_version: str
    notes: str | None = None

    def missing_labels(self) -> list[str]:
        """The label fields still to fill in; empty when the record is fully labelled."""
        missing = [
            name
            for name in ("question", "category", "answerable", "difficulty", "source")
            if getattr(self, name) is None
        ]
        if self.answerable:
            if not self.gold_answer:
                missing.append("gold_answer")
            if not self.evidence:
                missing.append("evidence")
        return missing


@dataclass(frozen=True, slots=True)
class Problem:
    """One thing wrong with the golden file; `record_id` is None for file-wide problems."""

    record_id: str | None
    message: str

    def __str__(self) -> str:
        return f"{self.record_id}: {self.message}" if self.record_id else self.message


PageText = Callable[[str, int], str | None]  # (document, page) -> text, None if unknown


def load_golden(path: Path) -> tuple[list[GoldenRecord], list[Problem]]:
    """Read a JSONL file; lines that don't parse are reported, not raised."""
    records: list[GoldenRecord] = []
    problems: list[Problem] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            records.append(GoldenRecord.model_validate(json.loads(line)))
        except (json.JSONDecodeError, ValidationError) as error:
            problems.append(Problem(None, f"line {number}: {_first_line(error)}"))
    return records, problems


def check(
    records: Sequence[GoldenRecord],
    config: GoldenConfig,
    page_text: PageText | None = None,
) -> list[Problem]:
    """Every rule from §12.1 and Appendix A. Quotes are checked only if `page_text` is given."""
    problems = _check_ids(records)
    for record in records:
        problems.extend(_check_record(record, config, page_text))
    problems.extend(_check_counts(records, config))
    return problems


def quote_score(quote: str, text: str) -> float:
    """How well the quote matches its best window in the text, from 0 to 1, after
    normalizing case, whitespace, quotes and dashes (fuzzy, as in §12.1)."""
    needle, haystack = normalize(quote), normalize(text)
    if not needle:
        return 0.0
    if needle in haystack:
        return 1.0
    size = len(needle)
    starts = {max(0, block.a - block.b) for block in _blocks(haystack, needle)}
    best = 0.0
    for start in starts:
        window = haystack[start : start + size]
        best = max(best, SequenceMatcher(None, window, needle, autojunk=False).ratio())
    return best


def normalize(text: str) -> str:
    """Lowercase, NFKC, straight quotes and hyphens, single spaces."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub("[\u2018\u2019\u201b`]", "'", text)
    text = re.sub("[\u201c\u201d\u201f]", '"', text)
    text = re.sub("[\u2010-\u2015\u2212]", "-", text)
    return re.sub(r"\s+", " ", text).strip()


def summary(records: Sequence[GoldenRecord]) -> dict[str, dict[str, int]]:
    """Counts for the datasheet: by category, split, source, difficulty and answerable."""
    fields = ("category", "split", "source", "difficulty", "answerable")
    return {
        field: dict(sorted(Counter(str(getattr(r, field)) for r in records).items()))
        for field in fields
    }


def labelled(records: Sequence[GoldenRecord]) -> int:
    """How many records have every label filled in."""
    return sum(1 for record in records if not record.missing_labels())


def template(seeds: Sequence[dict[str, Any]], config: GoldenConfig) -> list[GoldenRecord]:
    """A blank golden file: the seed questions, then empty slots up to `size`.

    Questions, categories and sources come from the seed file; every label is empty.
    Splits are proposed at random within each category (fixed seed), test share
    `test_fraction`; the maintainer may change them before the first commit.
    """
    rows: list[dict[str, Any]] = []
    for number, seed in enumerate(seeds, start=1):
        rows.append(
            {
                "id": f"q{number:03d}",
                "question": seed["question"],
                "category": seed["category"].replace("-", "_"),
                "source": _SEED_SOURCES[seed["source_type"]],
                "source_url": seed.get("source"),
                "notes": f"from {seed['id']}",
            }
        )
    for number in range(len(seeds) + 1, config.size + 1):
        rows.append({"id": f"q{number:03d}", "source": "human", "notes": "new question"})
    splits = propose_splits(
        [(row["id"], row.get("category") or "new") for row in rows],
        config.test_fraction,
        config.split_seed,
    )
    return [
        GoldenRecord.model_validate(
            {**row, "split": splits[row["id"]], "dataset_version": config.dataset_version}
        )
        for row in rows
    ]


def propose_splits(
    items: Sequence[tuple[str, str]], test_fraction: float, seed: int
) -> dict[str, Split]:
    """Put `count_test_questions(n, test_fraction)` items in test, in proportion per group.

    Each group gets the floor of its share; the remaining test places go to the groups
    with the largest remainders. Within a group, a seeded shuffle picks the test items.
    """
    groups: dict[str, list[str]] = {}
    for item_id, group in items:
        groups.setdefault(group, []).append(item_id)
    shares = {group: test_fraction * len(ids) for group, ids in groups.items()}
    quotas = {group: int(share) for group, share in shares.items()}
    left = count_test_questions(len(items), test_fraction) - sum(quotas.values())
    by_remainder = sorted(groups, key=lambda group: (-(shares[group] - quotas[group]), group))
    for group in by_remainder[:left]:
        quotas[group] += 1
    rng = random.Random(seed)
    splits: dict[str, Split] = {}
    for group in sorted(groups):
        ids = sorted(groups[group])
        rng.shuffle(ids)
        for position, item_id in enumerate(ids):
            splits[item_id] = "test" if position < quotas[group] else "dev"
    return splits


def count_test_questions(size: int, test_fraction: float) -> int:
    """Test questions for a set of `size`: the share rounded half up (4.5 -> 5)."""
    return int(test_fraction * size + 0.5)


def write_jsonl(records: Sequence[GoldenRecord], path: Path) -> None:
    """One JSON object per line, fields in Appendix A order, None kept as null."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(record.model_dump(mode="json"), ensure_ascii=False) for record in records]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_seeds(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as seed_file:
        seeds: list[dict[str, Any]] = yaml.safe_load(seed_file)
    return seeds


_SEED_SOURCES = {"faq": "faq-paraphrase", "synthetic": "synthetic"}


def _check_ids(records: Sequence[GoldenRecord]) -> list[Problem]:
    counts = Counter(record.id for record in records)
    return [Problem(item, "duplicate ID") for item, count in sorted(counts.items()) if count > 1]


def _check_record(
    record: GoldenRecord, config: GoldenConfig, page_text: PageText | None
) -> list[Problem]:
    problems = []
    if record.dataset_version != config.dataset_version:
        problems.append(Problem(record.id, f"dataset_version is not {config.dataset_version}"))
    missing = record.missing_labels()
    if missing:
        problems.append(Problem(record.id, "not labelled yet: " + ", ".join(missing)))
    if record.answerable is False and (record.gold_answer or record.evidence):
        problems.append(Problem(record.id, "unanswerable, but has a gold answer or evidence"))
    if record.answerable is False and record.category not in (None, *_NOT_ANSWERABLE):
        problems.append(Problem(record.id, f"unanswerable, but category is {record.category}"))
    if record.answerable is True and record.category in _NOT_ANSWERABLE:
        problems.append(Problem(record.id, f"category {record.category}, but answerable is true"))
    if page_text is not None:
        problems.extend(_check_quotes(record, config.quote_match, page_text))
    return problems


def _check_quotes(record: GoldenRecord, threshold: float, page_text: PageText) -> list[Problem]:
    problems = []
    for evidence in record.evidence:
        text = page_text(evidence.document, evidence.page)
        if text is None:
            problems.append(
                Problem(record.id, f"no parsed page {evidence.document} p. {evidence.page}")
            )
            continue
        score = quote_score(evidence.quote, text)
        if score < threshold:
            problems.append(
                Problem(
                    record.id,
                    f"quote not found on {evidence.document} p. {evidence.page}"
                    f" (best match {score:.2f} < {threshold})",
                )
            )
    return problems


def _check_counts(records: Sequence[GoldenRecord], config: GoldenConfig) -> list[Problem]:
    problems = []
    if len(records) != config.size:
        problems.append(Problem(None, f"{len(records)} questions, expected {config.size}"))
    answerable = sum(1 for record in records if record.answerable)
    if all(record.answerable is not None for record in records) and (
        answerable != config.answerable
    ):
        problems.append(Problem(None, f"{answerable} answerable, expected {config.answerable}"))
    test = sum(1 for record in records if record.split == "test")
    expected_test = count_test_questions(len(records), config.test_fraction)
    if test != expected_test:
        problems.append(Problem(None, f"{test} test questions, expected {expected_test}"))
    synthetic = sum(1 for record in records if record.source == "synthetic")
    if records and synthetic / len(records) > config.synthetic_cap:
        problems.append(
            Problem(
                None, f"{synthetic} synthetic questions, over the {config.synthetic_cap:.0%} cap"
            )
        )
    return problems


def _blocks(haystack: str, needle: str) -> list[Any]:
    return SequenceMatcher(None, haystack, needle, autojunk=False).get_matching_blocks()


def _first_line(error: Exception) -> str:
    """The error's first two lines: for a validation error, its count and the field."""
    return " ".join(line.strip() for line in str(error).splitlines()[:2])
