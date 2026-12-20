from typing import Any

from verity_rag.ingest.layout import clean_layout, is_false_table, reattach_margin_notes

WIDTHS = {1: 595.0, 2: 595.0}


def item(
    text: str, x0: float, x1: float, top: float, page: int = 1, kind: str = "text"
) -> dict[str, Any]:
    return {
        "type": kind,
        "text": text,
        "section_path": ["PART I"],
        "provenance": [{"page_no": page, "bbox": [x0, top, x1, top + 10]}],
    }


def table(rows: list[list[str]]) -> dict[str, Any]:
    return {
        "type": "table",
        "text": "| table |",
        "cells": rows,
        "section_path": ["PART I"],
        "provenance": [{"page_no": 1, "bbox": [57.0, 80.0, 524.0, 700.0]}],
    }


BODY = "x" * 160  # long enough to be a body cell


def test_margin_notes_move_onto_the_body_item_beside_them() -> None:
    # As on employees-provident-fund-act p5: notes grouped before the body.
    items = [
        item("[§ 2,1 of 1985.]", 57.6, 102.6, 111.5),
        item("Employer to communicate to member.", 58.3, 106.3, 459.7),
        item("(k) shall deduct from the income", 197.1, 523.4, 110.2, kind="list_item"),
        item("5A. Where an employer is notified", 129.6, 523.4, 458.2),
        item("6. (1) The accounts of the Fund", 129.6, 523.5, 530.2),
    ]

    cleaned = reattach_margin_notes(items, WIDTHS)

    assert [entry["text"] for entry in cleaned] == [
        "(k) shall deduct from the income",
        "5A. Where an employer is notified",
        "6. (1) The accounts of the Fund",
    ]
    assert cleaned[0]["margin_notes"] == ["[§ 2,1 of 1985.]"]
    assert cleaned[1]["margin_notes"] == ["Employer to communicate to member."]
    assert "margin_notes" not in cleaned[2]
    assert len(cleaned[1]["provenance"]) == 2  # the note's box is kept for highlighting


def test_two_notes_beside_one_item_keep_their_order() -> None:
    items = [
        item("[§ 2,21 of 2008.]", 59.2, 107.9, 90.0),
        item("[§ 3, Law 53 of 1973.]", 59.2, 123.7, 80.1),
        item("(7) Every application to a labour tribunal", 130.3, 524.4, 80.2),
    ]

    [cleaned] = reattach_margin_notes(items, WIDTHS)

    assert cleaned["margin_notes"] == ["[§ 3, Law 53 of 1973.]", "[§ 2,21 of 2008.]"]


def test_a_page_without_a_body_column_is_left_alone() -> None:
    items = [item("Short title.", 72.0, 117.0, 100.0), item("1. This Act", 200.0, 300.0, 100.0)]

    assert reattach_margin_notes(items, WIDTHS) == items


def test_a_note_alone_on_its_page_stays_an_item() -> None:
    items = [item("1. Body text", 130.0, 524.0, 100.0), item("Lonely note.", 60.0, 100.0, 50.0)]
    items[1]["provenance"][0]["page_no"] = 2
    widths = WIDTHS

    assert [entry["text"] for entry in reattach_margin_notes(items, widths)] == [
        "1. Body text",
        "Lonely note.",
    ]


def test_a_false_table_is_detected_and_a_real_one_is_not() -> None:
    false = table([["Meeting of the Council.", "26. (1) " + BODY], ["Minutes.", "28. " + BODY]])
    three_columns = table([["Age", "Rate", "Note"], ["55", "8%", BODY]])
    form = table([["1.", "Name and address of factory " + BODY], ["2.", "Occupier " + BODY]])
    short = table([["Age", "Rate"], ["55", "8%"]])

    assert is_false_table(false)
    assert not is_false_table(three_columns)
    assert not is_false_table(form)
    assert not is_false_table(short)
    assert not is_false_table(item(BODY, 130.0, 524.0, 100.0))


def test_a_false_table_becomes_text_items_with_their_notes() -> None:
    false = table(
        [
            ["Chairman of the Council.", "25. (1) " + BODY],
            ["Chairman of the Council.", "(2) continued " + BODY],  # a spanned cell, repeated
            ["", "(3) " + BODY],
            ["Meeting of the Council.", "26. (1) " + BODY],
        ]
    )

    cleaned = clean_layout([false], WIDTHS)

    assert [entry["type"] for entry in cleaned] == ["text"] * 4
    assert [entry["text"][:7] for entry in cleaned] == ["25. (1)", "(2) con", "(3) xxx", "26. (1)"]
    assert [entry["margin_notes"] for entry in cleaned] == [
        ["Chairman of the Council."],
        [],
        [],
        ["Meeting of the Council."],
    ]
    assert cleaned[0]["provenance"] == false["provenance"]
