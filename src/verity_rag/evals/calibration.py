"""Judge calibration (docs/design.md §12.3 step 4): agreement between the judge and
hand labels, per criterion, as Cohen's κ.

A calibration sheet holds answers from eval runs, each with the sources it was
written from, its (sentence, source) pairs and empty label fields. Labels follow
docs/labeling-guide.md and are filled in blind to the judge. `calibrate` then runs
the judge on every labelled answer (cached, so a re-run is free) and reports, for
correctness (yes / partial / no), faithfulness (yes / no) and citation support
(yes / no, one decision per pair), the agreement, κ and the confusion matrix.
"""

import hashlib
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from pydantic import BaseModel, ConfigDict

from verity_rag.evals.judge import Judgement, Support
from verity_rag.evals.metrics import Verdict
from verity_rag.evals.run import QuestionResult, RunMeta
from verity_rag.generation.citations import citation_pairs
from verity_rag.retrieval.dense import RetrievedChunk

Criterion = Literal["correct", "faithful", "citation"]
Half = Literal["draft", "measure"]
CLASSES: dict[Criterion, tuple[str, ...]] = {
    "correct": ("yes", "partial", "no"),
    "faithful": ("yes", "no"),
    "citation": ("yes", "no"),
}


class SheetSource(BaseModel):
    """A source as the generator saw it, labelled S1, S2, ..."""

    model_config = ConfigDict(extra="forbid")

    label: str
    chunk_id: str
    source_id: str
    title: str
    section_path: str | None
    page_start: int
    page_end: int
    content: str

    def chunk(self) -> RetrievedChunk:
        return RetrievedChunk(
            self.chunk_id,
            self.source_id,
            self.title,
            self.section_path,
            self.page_start,
            self.page_end,
            self.content,
            None,
        )


class SheetPair(BaseModel):
    """One (sentence, cited source) pair and its hand label."""

    model_config = ConfigDict(extra="forbid")

    sentence: str
    label: str
    supported: Support | None = None


class SheetItem(BaseModel):
    """One answer to label: `correct`, `faithful` and every pair's `supported`."""

    model_config = ConfigDict(extra="forbid")

    id: str
    run_id: str
    question_id: str
    question: str
    gold_answer: str
    answer: str
    sources: list[SheetSource]
    pairs: list[SheetPair]
    correct: Verdict | None = None
    faithful: Support | None = None
    notes: str = ""

    @property
    def labelled(self) -> bool:
        return (
            self.correct is not None
            and self.faithful is not None
            and all(pair.supported is not None for pair in self.pairs)
        )


def sheet_items(
    meta: RunMeta,
    results: Sequence[QuestionResult],
    questions: dict[str, tuple[str, str]],
    chunks: Callable[[Sequence[str]], dict[str, RetrievedChunk]],
    top_k: int,
    start: int = 1,
) -> list[SheetItem]:
    """Blank items for a run's judged answers: answerable questions the system answered.
    `questions` maps an id to (question, gold answer); `chunks` fetches chunks by id."""
    items: list[SheetItem] = []
    for result in results:
        if not result.generated or not result.answerable or result.abstained:
            continue
        if result.generation_error or not result.answer.strip() or result.id not in questions:
            continue
        ids = result.sources or [record.chunk_id for record in result.retrieved[:top_k]]
        found = chunks([part for source in ids for part in source.split("+")])
        sources = [
            SheetSource(
                label=f"S{position}",
                chunk_id=source,
                source_id=parts[0].source_id,
                title=parts[0].title,
                section_path=parts[0].section_path,
                page_start=min(part.page_start for part in parts),
                page_end=max(part.page_end for part in parts),
                content="\n".join(part.content for part in parts),
            )
            for position, (source, parts) in enumerate(
                ((source, _parts(source, found)) for source in ids), start=1
            )
            if parts
        ]
        question, gold = questions[result.id]
        items.append(
            SheetItem(
                id=f"c{start + len(items):03d}",
                run_id=meta.run_id,
                question_id=result.id,
                question=question,
                gold_answer=gold,
                answer=result.answer,
                sources=sources,
                pairs=[
                    SheetPair(sentence=pair.sentence, label=pair.label)
                    for pair in citation_pairs(result.answer)
                ],
            )
        )
    return items


def _parts(source: str, found: dict[str, RetrievedChunk]) -> list[RetrievedChunk]:
    """The chunks of a source, in page order as context assembly merged them."""
    parts = [found[part] for part in source.split("+") if part in found]
    return sorted(parts, key=lambda part: part.page_start)


def cohen_kappa(first: Sequence[str], second: Sequence[str]) -> float | None:
    """Cohen's κ for two raters over the same items; None when undefined (no items, or
    chance agreement of 1, as when both raters use one class throughout)."""
    if len(first) != len(second):
        raise ValueError("both raters must label the same items")
    if not first:
        return None
    n = len(first)
    observed = sum(a == b for a, b in zip(first, second, strict=True)) / n
    counts_first, counts_second = Counter(first), Counter(second)
    expected = sum(counts_first[c] * counts_second[c] for c in counts_first) / n**2
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


@dataclass(frozen=True, slots=True)
class Repeats:
    """What judging the borderline answers several times changed (§12.3 step 6)."""

    runs: int
    borderline: int
    flipped: int  # borderline answers where any decision differed between runs
    single: list["Agreement"]  # agreement with the first run only


@dataclass(frozen=True, slots=True)
class Agreement:
    """Hand labels against the judge for one criterion."""

    criterion: Criterion
    pairs: list[tuple[str, str]]  # (hand, judge), where both decided
    undecided: int  # labelled items the judge gave no decision on

    @property
    def kappa(self) -> float | None:
        return cohen_kappa([hand for hand, _ in self.pairs], [judge for _, judge in self.pairs])

    @property
    def observed(self) -> float | None:
        if not self.pairs:
            return None
        return sum(hand == judge for hand, judge in self.pairs) / len(self.pairs)

    def confusion(self) -> dict[tuple[str, str], int]:
        return dict(Counter(self.pairs))


def agreements(items: Sequence[SheetItem], judgements: Sequence[Judgement]) -> list[Agreement]:
    """Per criterion, the (hand, judge) label pairs of the labelled items."""
    found: dict[Criterion, list[tuple[str, str]]] = {c: [] for c in CLASSES}
    undecided: Counter[Criterion] = Counter()
    for item, judgement in zip(items, judgements, strict=True):
        _add(found, undecided, "correct", item.correct, judgement.verdict)
        _add(found, undecided, "faithful", item.faithful, judgement.faithful)
        supported = judgement.supported or [None] * len(item.pairs)
        for pair, judge in zip(item.pairs, supported, strict=False):
            _add(found, undecided, "citation", pair.supported, judge)
    return [Agreement(c, found[c], undecided[c]) for c in CLASSES]


def judge_sheet(
    items: Sequence[SheetItem],
    judge: Callable[[Sequence[SheetItem], int], list[Judgement]],
    borderline_runs: int,
) -> tuple[list[Judgement], Repeats | None]:
    """Judge every item once, then the borderline ones again up to `borderline_runs` times,
    and keep the majority. `judge` takes the items and the run's number, from 1."""
    judgements = judge(items, 1)
    if borderline_runs == 1:
        return judgements, None
    single = agreements(items, judgements)
    again = [n for n, judgement in enumerate(judgements) if borderline(judgement)]
    later = [judge([items[n] for n in again], run) for run in range(2, borderline_runs + 1)]
    changed = 0
    for position, n in enumerate(again):
        runs = [judgements[n], *(found[position] for found in later)]
        changed += flipped(runs)
        judgements[n] = majority(runs)
    return judgements, Repeats(borderline_runs, len(again), changed, single)


def borderline(judgement: Judgement) -> bool:
    """Whether to judge the answer again (§12.3 step 6): it was graded `partial`, or the
    faithfulness verdict contradicts the pair verdicts. The hand labels play no part."""
    if judgement.verdict is None or judgement.faithful is None:
        return False
    all_supported = all(supported == "yes" for supported in judgement.supported)
    return judgement.verdict == "partial" or (judgement.faithful == "yes") != all_supported


def majority(runs: Sequence[Judgement]) -> Judgement:
    """The first run, with every decision replaced by the most common one across the
    runs. On a tie, as when three runs give three grades, the first run's decision stays."""
    first = runs[0]
    return replace(
        first,
        verdict=_most_common([run.verdict for run in runs]),
        faithful=_most_common([run.faithful for run in runs]),
        supported=[
            _most_common([run.supported[n] for run in runs if n < len(run.supported)])
            for n in range(len(first.supported))
        ],
    )


def flipped(runs: Sequence[Judgement]) -> bool:
    """Whether any two runs decided anything differently."""
    return any(
        (run.verdict, run.faithful, run.supported)
        != (runs[0].verdict, runs[0].faithful, runs[0].supported)
        for run in runs[1:]
    )


def _most_common[Decision](decisions: Sequence[Decision | None]) -> Decision | None:
    """Ties go to the earliest: `Counter.most_common` keeps first-seen order."""
    made = [decision for decision in decisions if decision is not None]
    return Counter(made).most_common(1)[0][0] if made else None


def _add(
    found: dict[Criterion, list[tuple[str, str]]],
    undecided: Counter[Criterion],
    criterion: Criterion,
    hand: str | None,
    judge: str | None,
) -> None:
    if hand is None:
        return
    if judge is None:
        undecided[criterion] += 1
        return
    found[criterion].append((hand, judge))


def render_calibration(
    agreements_: Sequence[Agreement],
    items: int,
    judge: str,
    prompt: str,
    target: float,
    part: Half | None = None,
    repeats: Repeats | None = None,
) -> str:
    """The calibration report: κ per criterion, then each confusion matrix. `part` is
    the half of the sheet the answers are from, if not all of it; `repeats` says what
    the majority vote on borderline answers changed."""
    lines = [
        "# Judge calibration",
        "",
        f"Judge `{judge}` with prompt `{prompt}`, against hand labels on {items} answers.",
        *([f"The answers are the sheet's `{part}` half, split by question."] if part else []),
        f"Target: κ ≥ {target:.2f} on every criterion (docs/design.md §12.3).",
        "",
        "| Criterion | Labels | Agreement | Cohen's κ | Meets target | Judge undecided |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for found in agreements_:
        kappa = found.kappa
        lines.append(
            f"| {found.criterion} | {len(found.pairs)} | {_share(found.observed)} | "
            f"{_kappa(kappa)} | "
            f"{'-' if kappa is None else ('yes' if kappa >= target else 'no')} | "
            f"{found.undecided} |"
        )
    if repeats:
        lines += _repeats_section(repeats, agreements_)
    for found in agreements_:
        classes = CLASSES[found.criterion]
        matrix = found.confusion()
        lines += [
            "",
            f"## {found.criterion}: hand label (rows) against the judge (columns)",
            "",
            "| Hand \\ judge | " + " | ".join(classes) + " |",
            "| --- | " + " | ".join("---" for _ in classes) + " |",
        ]
        for hand in classes:
            cells = " | ".join(str(matrix.get((hand, judge), 0)) for judge in classes)
            lines.append(f"| {hand} | {cells} |")
    return "\n".join(lines) + "\n"


def _repeats_section(repeats: Repeats, final: Sequence[Agreement]) -> list[str]:
    lines = [
        "",
        f"## Majority of {repeats.runs} runs",
        "",
        f"The judge ran {repeats.runs} times on the {repeats.borderline} borderline answers: "
        "graded `partial`, or with a faithfulness verdict that contradicts the pair verdicts. "
        f"It changed at least one decision on {repeats.flipped} of them. The table above "
        "uses the majority.",
        "",
        "| Criterion | κ, one run | κ, majority |",
        "| --- | --- | --- |",
    ]
    for one, many in zip(repeats.single, final, strict=True):
        lines.append(f"| {one.criterion} | {_kappa(one.kappa)} | {_kappa(many.kappa)} |")
    return lines


def _kappa(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def half(question_id: str, seed: int) -> Half:
    """Which half of the sheet a question's answers are in: a prompt is drafted from one
    and measured on the other. It goes by question, so answers to the same question,
    which tend to fail alike, never sit in both halves."""
    digest = hashlib.sha256(f"{seed}:{question_id}".encode()).digest()
    return "measure" if digest[0] % 2 else "draft"


def _share(value: float | None) -> str:
    return "-" if value is None else f"{value:.0%}"
