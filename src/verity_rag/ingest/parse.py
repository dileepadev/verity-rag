"""Parse PDFs with Docling into normalized JSON with page provenance (design §8.2).

Only `DoclingParser` imports Docling and pypdfium2 (the `ingest` dependency group). The rest
works on `docling-core` types, so it can be tested without Docling's models.
"""

import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any, Protocol

from docling_core.types.doc import (
    DocItem,
    DoclingDocument,
    ImageRefMode,
    ListItem,
    SectionHeaderItem,
    TableItem,
    TextItem,
    TitleItem,
)

from verity_rag.config import IngestConfig, PageImageConfig
from verity_rag.ingest.fetch import Source

logger = logging.getLogger(__name__)

NORMALIZED_VERSION = 2  # bump when the normalized.json format changes


@dataclass(frozen=True, slots=True)
class ParseStats:
    """The §8.2 quality numbers for one parsed document."""

    pages: int
    text_layer_pages: int
    ocr_pages: int
    tables: int
    characters: int
    seconds: float


@dataclass(frozen=True, slots=True)
class Converted:
    """Docling's output for one PDF, plus which pages had a text layer before OCR."""

    document: DoclingDocument
    text_layer_pages: frozenset[int]


class Converter(Protocol):
    def __call__(self, pdf_path: Path) -> Converted: ...


def parser_fingerprint(config: IngestConfig) -> str:
    """Changes whenever a parse would give different output: settings, Docling, our format."""
    settings = {
        "ocr": config.ocr.model_dump(),
        "table_mode": config.table_mode,
        "page_images": config.page_images.model_dump(),
        "docling": _installed_version("docling"),
        "docling_core": _installed_version("docling-core"),
        "normalized_version": NORMALIZED_VERSION,
    }
    canonical = json.dumps(settings, sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _installed_version(package: str) -> str:
    try:
        return version(package)
    except Exception:  # not installed, e.g. in CI without the ingest group
        return "missing"


def document_dir(data_dir: Path, source_id: str) -> Path:
    return data_dir / "parsed" / source_id


def parse_document(
    source: Source,
    sha256: str,
    pdf_path: Path,
    data_dir: Path,
    convert: Converter,
    page_images: PageImageConfig,
) -> ParseStats:
    """Convert one PDF and write `docling.json`, `normalized.json` and the page images."""
    started = time.perf_counter()
    converted = convert(pdf_path)
    out_dir = document_dir(data_dir, source.id)
    out_dir.mkdir(parents=True, exist_ok=True)
    image_paths = save_page_images(converted.document, data_dir, source.id, page_images)
    converted.document.save_as_json(out_dir / "docling.json", image_mode=ImageRefMode.PLACEHOLDER)
    normalized = normalize(converted.document, source, sha256, converted.text_layer_pages)
    for page in normalized["pages"]:
        page["image"] = image_paths.get(page["page_no"])
    stats = stats_from_normalized(normalized, seconds=time.perf_counter() - started)
    normalized["stats"] = asdict(stats)
    (out_dir / "normalized.json").write_text(
        json.dumps(normalized, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return stats


def load_stats(data_dir: Path, source_id: str) -> ParseStats | None:
    """Stats saved by an earlier parse, for documents that are skipped this run."""
    path = document_dir(data_dir, source_id) / "normalized.json"
    if not path.is_file():
        return None
    stats = json.loads(path.read_text(encoding="utf-8")).get("stats")
    return ParseStats(**stats) if stats else None


def save_page_images(
    document: DoclingDocument, data_dir: Path, source_id: str, config: PageImageConfig
) -> dict[int, str]:
    """Write each page image Docling rendered; returns page number to path (from data_dir)."""
    out_dir = data_dir / "pages" / source_id
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[int, str] = {}
    for page_no, page in sorted(document.pages.items()):
        image = page.image.pil_image if page.image is not None else None
        if image is None:
            continue
        path = out_dir / f"{page_no:04d}.{config.format}"
        image.convert("RGB").save(path, format=config.format.upper(), quality=config.quality)
        paths[page_no] = str(path.relative_to(data_dir))
    return paths


def normalize(
    document: DoclingDocument,
    source: Source,
    sha256: str,
    text_layer_pages: frozenset[int],
) -> dict[str, Any]:
    """Our format for chunking: pages, then items in reading order with section paths."""
    items: list[dict[str, Any]] = []
    sections = _Sections()
    characters: dict[int, int] = {}
    for item, _depth in document.iterate_items():
        if not isinstance(item, DocItem) or not item.prov:
            continue
        sections = sections.after(item)
        record = _item_record(item, document, sections.path)
        items.append(record)
        for provenance in record["provenance"]:
            page_no = provenance["page_no"]
            characters[page_no] = characters.get(page_no, 0) + len(record["text"])
    pages = [
        {
            "page_no": page_no,
            "width": page.size.width,
            "height": page.size.height,
            "text_layer": page_no in text_layer_pages,
            "characters": characters.get(page_no, 0),
            "image": None,
        }
        for page_no, page in sorted(document.pages.items())
    ]
    return {
        "normalized_version": NORMALIZED_VERSION,
        "source": source.model_dump(mode="json"),
        "sha256": sha256,
        "page_count": len(pages),
        "pages": pages,
        "items": items,
    }


@dataclass(frozen=True, slots=True)
class _Sections:
    """The current title and heading stack while walking a document in reading order."""

    title: str | None = None
    headings: tuple[str, ...] = ()

    def after(self, item: DocItem) -> "_Sections":
        """A title starts a new path; a level-n heading replaces levels n and deeper."""
        if isinstance(item, TitleItem):
            return _Sections(item.text, ())
        if isinstance(item, SectionHeaderItem):
            return _Sections(self.title, (*self.headings[: item.level - 1], item.text))
        return self

    @property
    def path(self) -> list[str]:
        return [*([self.title] if self.title else []), *self.headings]


def _item_record(
    item: DocItem, document: DoclingDocument, section_path: list[str]
) -> dict[str, Any]:
    provenance = []
    for prov in item.prov:
        page_height = document.pages[prov.page_no].size.height
        box = prov.bbox.to_top_left_origin(page_height)
        provenance.append(
            {
                "page_no": prov.page_no,
                "bbox": [round(box.l, 2), round(box.t, 2), round(box.r, 2), round(box.b, 2)],
            }
        )
    record: dict[str, Any] = {
        "type": item.label.value,
        "text": "",
        "section_path": list(section_path),
        "provenance": provenance,
    }
    if isinstance(item, TableItem):
        record["text"] = item.export_to_markdown(document)
        record["cells"] = [[cell.text for cell in row] for row in item.data.grid]
    elif isinstance(item, ListItem) and item.marker:
        # Docling keeps "9." or "(2)" apart from the text: keep the section numbers.
        record["text"] = f"{item.marker} {item.text}"
    elif isinstance(item, TextItem):
        record["text"] = item.text
    return record


def stats_from_normalized(normalized: dict[str, Any], *, seconds: float) -> ParseStats:
    pages = normalized["pages"]
    return ParseStats(
        pages=len(pages),
        text_layer_pages=sum(1 for page in pages if page["text_layer"]),
        ocr_pages=sum(1 for page in pages if not page["text_layer"] and page["characters"] > 0),
        tables=sum(1 for item in normalized["items"] if item["type"] == "table"),
        characters=sum(page["characters"] for page in pages),
        seconds=round(seconds, 1),
    )


class DoclingParser:
    """The real converter: Docling with Tesseract OCR and page images (ingest group only)."""

    def __init__(self, config: IngestConfig) -> None:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import (
            PdfPipelineOptions,
            TableFormerMode,
            TableStructureOptions,
            TesseractCliOcrOptions,
        )
        from docling.document_converter import DocumentConverter, PdfFormatOption

        options = PdfPipelineOptions(
            do_ocr=config.ocr.enabled,
            ocr_options=TesseractCliOcrOptions(lang=list(config.ocr.languages)),
            do_table_structure=True,
            table_structure_options=TableStructureOptions(
                mode=TableFormerMode.ACCURATE
                if config.table_mode == "accurate"
                else TableFormerMode.FAST
            ),
            generate_page_images=True,
            images_scale=config.page_images.scale,
        )
        self._converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )

    def __call__(self, pdf_path: Path) -> Converted:
        result = self._converter.convert(pdf_path)
        return Converted(result.document, _text_layer_pages(pdf_path))


def _text_layer_pages(pdf_path: Path) -> frozenset[int]:
    """Pages (1-based) whose PDF text layer has any non-space text, read before OCR."""
    import pypdfium2

    pdf = pypdfium2.PdfDocument(pdf_path)
    try:
        pages = set()
        for index in range(len(pdf)):
            text_page = pdf[index].get_textpage()
            if text_page.get_text_range().strip():
                pages.add(index + 1)
        return frozenset(pages)
    finally:
        pdf.close()
