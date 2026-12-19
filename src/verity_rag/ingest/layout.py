"""Layout cleanup before chunking (#69): margin notes and false tables.

These Acts print section titles ("Short title.") and amendment citations
("[§ 2, 8 of 1971.]") in the left margin. Docling keeps their text, but groups the
notes before the body or reads the whole page as a 2-column table (notes | body);
see the parsing spot-check in docs/error-analysis.md. This step, switched on by
`chunking.layout_cleanup`:

1. turns each false table back into text items, one per row, with the row's
   margin note attached;
2. moves every margin note onto the body item it sits beside: the item on the same
   page whose top is nearest the note's top.

A body item then carries `margin_notes`, the notes' texts from top to bottom, and
the notes' boxes join its provenance. Notes merged into body text by the parser
stay where they are.
"""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

BODY_MIN_WIDTH = 0.4  # of the page width: items this wide mark the body column
MARGIN_MAX_WIDTH = 0.2  # of the page width: a margin note is at most this wide
MARGIN_GAP = 2.0  # points: a note ends left of the body column, within this slack
FALSE_TABLE_RATIO = 4  # column 2 holds at least 4 times the text of column 1
FALSE_TABLE_CELL = 150  # and at least one cell is longer than this
NOTE_TYPES = frozenset({"text", "list_item", "section_header"})
_FIELD_NUMBER = re.compile(r"^\(?\d{1,3}[A-Za-z]?[.)]?$")  # "1.", "10.", "(3)": a form's fields

Item = dict[str, Any]


def clean_layout(items: Sequence[Item], page_widths: Mapping[int, float]) -> list[Item]:
    """The items with false tables turned into text and margin notes reattached."""
    untabled = [
        row for item in items for row in (_untable(item) if is_false_table(item) else [item])
    ]
    return reattach_margin_notes(untabled, page_widths)


def is_false_table(item: Item) -> bool:
    """A 2-column table whose first column is short margin notes and whose second is
    body text (the spot-check rule), and not a form with numbered fields."""
    rows = item.get("cells") or []
    if item["type"] != "table" or not rows or any(len(row) != 2 for row in rows):
        return False
    notes = [row[0].strip() for row in rows if row[0].strip()]
    if notes and sum(bool(_FIELD_NUMBER.match(note)) for note in notes) * 2 > len(notes):
        return False
    first = sum(len(row[0]) for row in rows)
    second = sum(len(row[1]) for row in rows)
    longest = max(len(cell) for row in rows for cell in row)
    return second >= FALSE_TABLE_RATIO * first and longest > FALSE_TABLE_CELL


def _untable(table: Item) -> list[Item]:
    """One text item per row: column 2 is the text, column 1 its margin note. A note
    the parser repeats down a spanned cell is kept once."""
    items: list[Item] = []
    previous_note = ""
    for note, text in table["cells"]:
        note, text = note.strip(), text.strip()
        if not text:
            previous_note = note or previous_note
            continue
        new_note = note if note and note != previous_note else ""
        previous_note = note or previous_note
        items.append(
            {
                "type": "text",
                "text": text,
                "section_path": list(table["section_path"]),
                "provenance": [dict(box) for box in table["provenance"]],
                "margin_notes": [new_note] if new_note else [],
            }
        )
    return items


def reattach_margin_notes(items: Sequence[Item], page_widths: Mapping[int, float]) -> list[Item]:
    """Move each margin note onto the nearest body item on its page (see the module doc)."""
    body_left = _body_left(items, page_widths)
    notes: dict[int, list[int]] = defaultdict(list)  # body item index -> note indexes
    is_note: set[int] = set()
    tops: dict[int, list[tuple[float, int]]] = defaultdict(list)  # page -> (top, body index)
    for index, item in enumerate(items):
        if _is_margin_note(item, body_left, page_widths):
            is_note.add(index)
            continue
        for box in item["provenance"]:
            tops[box["page_no"]].append((box["bbox"][1], index))
    unattached: set[int] = set()
    for index in sorted(is_note):
        box = items[index]["provenance"][0]
        candidates = tops.get(box["page_no"])
        if not candidates:
            unattached.add(index)
            continue
        _, target = min(candidates, key=lambda top: (abs(top[0] - box["bbox"][1]), top[1]))
        notes[target].append(index)
    cleaned: list[Item] = []
    for index, item in enumerate(items):
        if index in is_note and index not in unattached:
            continue
        if index in notes:
            attached = sorted(notes[index], key=lambda i: items[i]["provenance"][0]["bbox"][1])
            item = item | {
                "margin_notes": [
                    *item.get("margin_notes", []),
                    *(items[i]["text"].strip() for i in attached),
                ],
                "provenance": [*item["provenance"], *(items[i]["provenance"][0] for i in attached)],
            }
        cleaned.append(item)
    return cleaned


def _body_left(items: Sequence[Item], page_widths: Mapping[int, float]) -> dict[int, float]:
    """Per page, the left edge of the body column: where its wide items start."""
    left: dict[int, float] = {}
    for item in items:
        for box in item["provenance"]:
            page, (x0, _, x1, _) = box["page_no"], box["bbox"]
            width = page_widths.get(page)
            if width and x1 - x0 >= BODY_MIN_WIDTH * width:
                left[page] = min(left.get(page, x0), x0)
    return left


def _is_margin_note(
    item: Item, body_left: Mapping[int, float], page_widths: Mapping[int, float]
) -> bool:
    if item["type"] not in NOTE_TYPES or len(item["provenance"]) != 1 or not item["text"].strip():
        return False
    box = item["provenance"][0]
    page, (x0, _, x1, _) = box["page_no"], box["bbox"]
    left, width = body_left.get(page), page_widths.get(page)
    return (
        left is not None
        and width is not None
        and x1 <= left + MARGIN_GAP
        and x1 - x0 <= MARGIN_MAX_WIDTH * width
    )
