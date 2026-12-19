"""Inline citations (docs/design.md §8.6): the generator cites sources as `[S2]`, and
answers also write `【S2】`, a section or line range next to the label, or several labels
in one bracket. Each sentence is paired with every source it cites, for
the verifier (§8.7 gate 3) and the judge (§12.3)."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

# A marker is a bracket that holds a source label: [S2], 【S2】, a run like [S1][S3], and
# the variants answers write: zero-width spaces around the label ([\u200bS8]\u200b), a
# section, line range or quote next to it ([S1 § 56(2)], [§ 4 S4], 【S1†L3-L5】), several
# labels in one bracket ([S1; S7]). Every label in the bracket is cited.
_ZERO_WIDTH = "\u200b\u200c\u200d\u2060\ufeff"
_GAP = rf"[\s{_ZERO_WIDTH}]*"
_TEXT = r"[^\[\]【】\n]{0,200}"  # within one bracket, on one line
_MARKER = rf"{_GAP}[\[【]{_TEXT}?(?<![A-Za-z0-9])S\d+{_TEXT}[\]】]"
_MARKERS = re.compile(rf"(?:{_MARKER})+")  # one run of markers
_LABEL = re.compile(r"(?<![A-Za-z0-9])S\d+")


@dataclass(frozen=True, slots=True)
class CitationPair:
    """One sentence of an answer and one source it cites."""

    sentence: str
    label: str  # "S2"


def citation_pairs(answer: str) -> list[CitationPair]:
    """Every (sentence, cited source) pair, in order. The text before a run of markers,
    back to the previous run, is the sentence it cites for; text after the last
    run cites nothing and makes no pair."""
    pairs: list[CitationPair] = []
    start = 0
    for markers in _MARKERS.finditer(answer):
        sentence = answer[start : markers.start()].strip(" \t\n.;:," + _ZERO_WIDTH)
        start = markers.end()
        if not sentence:
            continue
        for label in dict.fromkeys(_LABEL.findall(markers.group(0))):
            pairs.append(CitationPair(sentence, label))
    return pairs


def format_pairs(pairs: Sequence[CitationPair]) -> str:
    """`P1: "sentence" cites S2`, one per line, or a note that there are none."""
    if not pairs:
        return "(the answer cites no sources)"
    return "\n".join(
        f'P{number}: "{pair.sentence}" cites {pair.label}'
        for number, pair in enumerate(pairs, start=1)
    )
