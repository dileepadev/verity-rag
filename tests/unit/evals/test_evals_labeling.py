import json
from pathlib import Path

from verity_rag.evals.__main__ import _format_candidates
from verity_rag.evals.labeling import Candidate, ParsedCorpus

BOX = [0, 0, 1, 1]


def write_document(data_dir: Path) -> None:
    folder = data_dir / "parsed" / "epf-act"
    folder.mkdir(parents=True)
    items = [
        {"type": "text", "text": "24. (1) Where a member", "section_path": [],
         "provenance": [{"page_no": 1, "bbox": BOX}]},
        {"type": "text", "text": "attains the age of\nfifty-five years", "section_path": [],
         "provenance": [{"page_no": 1, "bbox": BOX}, {"page_no": 2, "bbox": BOX}]},
        {"type": "text", "text": "Payment of benefit.", "section_path": [],
         "provenance": [{"page_no": 2, "bbox": BOX}]},
    ]  # fmt: skip
    pages = [
        {"page_no": 1, "width": 600.0, "image": "pages/epf-act/0001.webp"},
        {"page_no": 2, "width": 600.0, "image": None},
    ]
    normalized = {"page_count": 2, "pages": pages, "items": items}
    (folder / "normalized.json").write_text(json.dumps(normalized), encoding="utf-8")


def test_page_text_joins_the_items_on_that_page(tmp_path: Path) -> None:
    write_document(tmp_path)
    corpus = ParsedCorpus(tmp_path)

    first = corpus.page("epf-act", 1)
    second = corpus.page("epf-act", 2)

    assert first is not None and second is not None
    assert first.text == "24. (1) Where a member\nattains the age of\nfifty-five years"
    assert first.image == tmp_path / "pages/epf-act/0001.webp"
    assert second.text.endswith("Payment of benefit.")
    assert second.image is None
    assert corpus.page("epf-act", 3) is None
    assert corpus.page_text("other-act", 1) is None


def test_a_clean_page_shows_margin_notes_on_the_item_they_belong_to(tmp_path: Path) -> None:
    folder = tmp_path / "parsed" / "epf-act"
    folder.mkdir(parents=True)
    items = [
        {"type": "text", "text": "Payment of benefit.", "section_path": [],
         "provenance": [{"page_no": 1, "bbox": [60, 100, 110, 110]}]},
        {"type": "text", "text": "24. (1) Where a member attains", "section_path": [],
         "provenance": [{"page_no": 1, "bbox": [130, 98, 520, 140]}]},
    ]  # fmt: skip
    pages = [{"page_no": 1, "width": 600.0, "image": None}]
    normalized = {"page_count": 1, "pages": pages, "items": items}
    (folder / "normalized.json").write_text(json.dumps(normalized), encoding="utf-8")
    corpus = ParsedCorpus(tmp_path)

    raw, clean = corpus.page("epf-act", 1), corpus.page("epf-act", 1, clean=True)

    assert raw is not None and clean is not None
    assert raw.text == "Payment of benefit.\n24. (1) Where a member attains"
    assert clean.text == "[margin] Payment of benefit.\n24. (1) Where a member attains"


def test_search_finds_a_phrase_across_line_breaks_and_case(tmp_path: Path) -> None:
    write_document(tmp_path)

    hits = ParsedCorpus(tmp_path).search("AGE OF  fifty-five")

    assert [(document, page) for document, page, _ in hits] == [("epf-act", 1), ("epf-act", 2)]
    assert "age of fifty-five" in hits[0][2]
    assert ParsedCorpus(tmp_path).search("sixty") == []


def test_candidates_are_listed_with_pages_and_scores() -> None:
    keyword = [Candidate("keyword", "epf-act", 10, 11, 1.2, "attains the\nage of fifty-five")]

    text = _format_candidates(keyword, [])

    assert "  1.200  epf-act pp. 10-11: attains the age of fifty-five" in text
    assert "Nearest chunks:\n  (none)" in text
