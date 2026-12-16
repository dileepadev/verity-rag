import json
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from test_ingest_parse import sample_document

from verity_rag.config import IngestConfig, OcrConfig, PageImageConfig
from verity_rag.ingest.parse import Converted, Converter
from verity_rag.ingest.pipeline import run

PDF = b"%PDF-1.4 fake"


class FakeResponse:
    status = 200

    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def getheader(self, name: str) -> str | None:
        return {"ETag": '"v1"'}.get(name)


def opener(request: urllib.request.Request, timeout: float) -> FakeResponse:
    if request.full_url.endswith("missing.pdf"):
        raise urllib.error.URLError("no route")
    return FakeResponse(PDF + request.full_url.encode())


class CountingConverter:
    calls = 0

    def __call__(self, pdf_path: Path) -> Converted:
        CountingConverter.calls += 1
        return Converted(sample_document(), frozenset({1, 2}))


def make_converter(config: IngestConfig) -> Converter:
    return CountingConverter()


@pytest.fixture
def project(tmp_path: Path) -> tuple[IngestConfig, Path]:
    registry = "".join(
        f'- id: {source_id}\n  title: "T"\n  publisher: "P"\n'
        f'  url: "https://ok.test/{source_id}.pdf"\n  language: en\n  license: "L"\n'
        for source_id in ("act-a", "act-b")
    )
    (tmp_path / "sources.yaml").write_text(registry, encoding="utf-8")
    config = IngestConfig(
        sources=Path("sources.yaml"),
        data_dir=Path("data"),
        allowed_hosts=["ok.test"],
        timeout_s=5,
        ocr=OcrConfig(languages=["eng"]),
        page_images=PageImageConfig(scale=1.0, format="webp", quality=75),
    )
    CountingConverter.calls = 0
    return config, tmp_path


def test_first_run_parses_every_document(project: tuple[IngestConfig, Path]) -> None:
    config, root = project

    reports = run(config, root, converter_factory=make_converter, opener=opener)

    assert [(r.source_id, r.fetch, r.parse) for r in reports] == [
        ("act-a", "new", "parsed"),
        ("act-b", "new", "parsed"),
    ]
    assert CountingConverter.calls == 2
    manifest = json.loads((root / "data" / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest) == {"act-a", "act-b"}


def test_second_run_skips_unchanged_documents(project: tuple[IngestConfig, Path]) -> None:
    config, root = project
    run(config, root, converter_factory=make_converter, opener=opener)

    reports = run(config, root, converter_factory=make_converter, opener=opener)

    assert [(r.fetch, r.parse) for r in reports] == [("unchanged", "skipped")] * 2
    assert reports[0].pages == 2  # the report still has the saved stats
    assert CountingConverter.calls == 2  # no new parses


def test_changed_parser_settings_parse_again(project: tuple[IngestConfig, Path]) -> None:
    config, root = project
    run(config, root, converter_factory=make_converter, opener=opener)

    changed = config.model_copy(update={"table_mode": "fast"})
    reports = run(changed, root, converter_factory=make_converter, opener=opener)

    assert [r.parse for r in reports] == ["parsed", "parsed"]
    assert CountingConverter.calls == 4


def test_a_failed_download_is_reported_and_the_rest_continue(
    project: tuple[IngestConfig, Path],
) -> None:
    config, root = project
    registry = root / "sources.yaml"
    registry.write_text(
        registry.read_text(encoding="utf-8").replace("act-b.pdf", "missing.pdf"), encoding="utf-8"
    )

    reports = run(config, root, converter_factory=make_converter, opener=opener)

    assert [(r.source_id, r.parse) for r in reports] == [("act-a", "parsed"), ("act-b", "failed")]
    assert reports[1].error is not None


def test_a_failed_parse_is_reported_and_not_marked_done(
    project: tuple[IngestConfig, Path],
) -> None:
    config, root = project

    def broken(config: IngestConfig) -> Converter:
        def convert(pdf_path: Path) -> Converted:
            raise RuntimeError("bad PDF")

        return convert

    reports = run(config, root, converter_factory=broken, opener=opener)

    assert [r.parse for r in reports] == ["failed", "failed"]
    manifest = (
        json.loads((root / "data" / "manifest.json").read_text(encoding="utf-8"))
        if (root / "data" / "manifest.json").is_file()
        else {}
    )
    assert all(entry.get("parsed_fingerprint") is None for entry in manifest.values())
