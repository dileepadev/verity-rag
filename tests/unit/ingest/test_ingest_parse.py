import json
from pathlib import Path

from docling_core.types.doc import (
    BoundingBox,
    CoordOrigin,
    DocItemLabel,
    DoclingDocument,
    ImageRef,
    ProvenanceItem,
    Size,
    TableCell,
    TableData,
)
from PIL import Image

from verity_rag.config import DEFAULT_CONFIG_PATH, PageImageConfig, load_settings
from verity_rag.ingest.fetch import Source
from verity_rag.ingest.parse import (
    Converted,
    load_stats,
    normalize,
    parse_document,
    parser_fingerprint,
    save_page_images,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SOURCE = Source(
    id="test-act",
    title="Test Act",
    publisher="Test Department",
    url="https://labourdept.gov.lk/test.pdf",
    language="en",
    license="test",
)
PAGE_HEIGHT = 800.0


def prov(page_no: int, top: float = 790, bottom: float = 770) -> ProvenanceItem:
    bbox = BoundingBox(l=10, t=top, r=200, b=bottom, coord_origin=CoordOrigin.BOTTOMLEFT)
    return ProvenanceItem(page_no=page_no, bbox=bbox, charspan=(0, 1))


def table() -> TableData:
    rows = [["Age", "Rate"], ["55", "8%"]]
    cells = [
        TableCell(
            text=text,
            start_row_offset_idx=r,
            end_row_offset_idx=r + 1,
            start_col_offset_idx=c,
            end_col_offset_idx=c + 1,
            column_header=r == 0,
        )
        for r, row in enumerate(rows)
        for c, text in enumerate(row)
    ]
    return TableData(num_rows=2, num_cols=2, table_cells=cells)


def sample_document(with_images: bool = False) -> DoclingDocument:
    """Two pages: a title, nested headings, text, a table on page 2."""
    document = DoclingDocument(name="test")
    for page_no in (1, 2):
        image = None
        if with_images:
            image = ImageRef.from_pil(Image.new("RGB", (60, 80), "white"), dpi=72)
        document.add_page(page_no=page_no, size=Size(width=600, height=PAGE_HEIGHT), image=image)
    document.add_title("Test Act", prov=prov(1))
    document.add_heading("Part I", level=1, prov=prov(1))
    document.add_heading("Section 1", level=2, prov=prov(1))
    document.add_text(DocItemLabel.TEXT, "Members may withdraw at 55.", prov=prov(1, 700, 680))
    group = document.add_list_group()
    document.add_list_item(
        "Benefits are paid monthly.", marker="(2)", prov=prov(1, 660, 640), parent=group
    )
    document.add_heading("Part II", level=1, prov=prov(2))
    document.add_table(table(), prov=prov(2, 600, 500))
    return document


def test_items_keep_reading_order_and_section_paths() -> None:
    normalized = normalize(sample_document(), SOURCE, "a" * 64, frozenset({1}))

    paths = [(item["type"], item["section_path"]) for item in normalized["items"]]
    assert paths == [
        ("title", ["Test Act"]),
        ("section_header", ["Test Act", "Part I"]),
        ("section_header", ["Test Act", "Part I", "Section 1"]),
        ("text", ["Test Act", "Part I", "Section 1"]),
        ("list_item", ["Test Act", "Part I", "Section 1"]),
        ("section_header", ["Test Act", "Part II"]),  # a level-1 heading drops Section 1
        ("table", ["Test Act", "Part II"]),
    ]


def test_bounding_boxes_use_top_left_origin() -> None:
    normalized = normalize(sample_document(), SOURCE, "a" * 64, frozenset({1}))

    text = normalized["items"][3]
    assert text["provenance"] == [{"page_no": 1, "bbox": [10.0, 100.0, 200.0, 120.0]}]


def test_list_items_keep_their_marker() -> None:
    normalized = normalize(sample_document(), SOURCE, "a" * 64, frozenset({1}))

    assert normalized["items"][4]["text"] == "(2) Benefits are paid monthly."


def test_tables_have_markdown_and_cells() -> None:
    normalized = normalize(sample_document(), SOURCE, "a" * 64, frozenset({1}))

    table_item = normalized["items"][-1]
    assert table_item["cells"] == [["Age", "Rate"], ["55", "8%"]]
    assert table_item["text"].startswith("|") and "Age" in table_item["text"]
    assert table_item["provenance"][0]["page_no"] == 2


def test_pages_record_text_layer_and_characters() -> None:
    normalized = normalize(sample_document(), SOURCE, "a" * 64, frozenset({1}))

    page_1, page_2 = normalized["pages"]
    assert normalized["page_count"] == 2
    assert page_1["text_layer"] is True
    assert page_2["text_layer"] is False
    expected = "Test ActPart ISection 1Members may withdraw at 55.(2) Benefits are paid monthly."
    assert page_1["characters"] == len(expected)
    assert normalized["source"]["id"] == "test-act"
    assert normalized["sha256"] == "a" * 64


def test_page_images_are_saved_in_the_configured_format(tmp_path: Path) -> None:
    config = PageImageConfig(scale=1.5, format="webp", quality=75)

    paths = save_page_images(sample_document(with_images=True), tmp_path, "test-act", config)

    assert paths == {1: "pages/test-act/0001.webp", 2: "pages/test-act/0002.webp"}
    with Image.open(tmp_path / paths[1]) as image:
        assert image.format == "WEBP"


def test_parse_document_writes_outputs_and_stats(tmp_path: Path) -> None:
    def fake_convert(pdf_path: Path) -> Converted:
        return Converted(sample_document(with_images=True), frozenset({1}))

    config = PageImageConfig(scale=1.0, format="jpeg", quality=70)
    stats = parse_document(SOURCE, "a" * 64, tmp_path / "x.pdf", tmp_path, fake_convert, config)

    out_dir = tmp_path / "parsed" / "test-act"
    assert (out_dir / "docling.json").is_file()
    normalized = json.loads((out_dir / "normalized.json").read_text(encoding="utf-8"))
    assert normalized["pages"][0]["image"] == "pages/test-act/0001.jpeg"
    assert stats.pages == 2
    assert stats.text_layer_pages == 1
    assert stats.ocr_pages == 1  # page 2 has no text layer but has text: OCR'd
    assert stats.tables == 1
    assert load_stats(tmp_path, "test-act") == stats


def test_load_stats_without_a_parse_is_none(tmp_path: Path) -> None:
    assert load_stats(tmp_path, "never-parsed") is None


def test_fingerprint_changes_with_parser_settings() -> None:
    config = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH).ingest
    changed = config.model_copy(update={"table_mode": "fast"})

    assert parser_fingerprint(config) == parser_fingerprint(config)
    assert parser_fingerprint(config) != parser_fingerprint(changed)
