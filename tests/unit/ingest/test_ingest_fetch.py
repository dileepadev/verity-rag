import hashlib
import io
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path

import pytest

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.ingest.fetch import (
    FetchError,
    Manifest,
    ManifestEntry,
    Source,
    SourceRegistryError,
    fetch_source,
    load_sources,
    manual_path,
    raw_path,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
PDF = b"%PDF-1.4 fake pdf body"
SOURCE = Source(
    id="test-act",
    title="Test Act",
    publisher="Test Department",
    url="https://labourdept.gov.lk/downloads/test.pdf",
    language="en",
    license="test",
)


class FakeResponse:
    def __init__(self, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.status = 200
        self._body = body
        self._headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def getheader(self, name: str) -> str | None:
        return self._headers.get(name)


class FakeOpener:
    """Returns queued responses (or raises queued errors) and records the requests."""

    def __init__(self, *results: FakeResponse | Exception) -> None:
        self.results = list(results)
        self.requests: list[urllib.request.Request] = []

    def __call__(self, request: urllib.request.Request, timeout: float) -> FakeResponse:
        self.requests.append(request)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(SOURCE.url, code, "status", Message(), io.BytesIO())


def write_registry(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(text, encoding="utf-8")
    return path


ENTRY = """- id: {id}
  title: "T"
  publisher: "P"
  url: "{url}"
  language: en
  supersedes: {supersedes}
  license: "L"
"""


def test_real_registry_is_valid() -> None:
    settings = load_settings(REPO_ROOT / DEFAULT_CONFIG_PATH)

    sources = load_sources(REPO_ROOT / settings.ingest.sources, settings.ingest.allowed_hosts)

    assert len(sources) >= 45


def test_registry_rejects_duplicate_ids(tmp_path: Path) -> None:
    entry = ENTRY.format(id="a", url="https://ok.test/a.pdf", supersedes="null")
    path = write_registry(tmp_path, entry + entry)

    with pytest.raises(SourceRegistryError, match="Duplicate"):
        load_sources(path, ["ok.test"])


@pytest.mark.parametrize("url", ["http://ok.test/a.pdf", "https://evil.test/a.pdf"])
def test_registry_rejects_urls_off_the_allowlist(tmp_path: Path, url: str) -> None:
    path = write_registry(tmp_path, ENTRY.format(id="a", url=url, supersedes="null"))

    with pytest.raises(SourceRegistryError, match="https"):
        load_sources(path, ["ok.test"])


def test_registry_rejects_unknown_supersedes(tmp_path: Path) -> None:
    path = write_registry(
        tmp_path, ENTRY.format(id="a", url="https://ok.test/a.pdf", supersedes="missing")
    )

    with pytest.raises(SourceRegistryError, match="supersedes"):
        load_sources(path, ["ok.test"])


@pytest.mark.parametrize("amends", ["[missing]", "[a]"], ids=["unknown", "itself"])
def test_registry_rejects_bad_amends(tmp_path: Path, amends: str) -> None:
    entry = ENTRY.format(id="a", url="https://ok.test/a.pdf", supersedes="null")
    path = write_registry(tmp_path, entry + f"  amends: {amends}\n")

    with pytest.raises(SourceRegistryError, match="amends"):
        load_sources(path, ["ok.test"])


def test_amends_is_recorded_and_hides_nothing(tmp_path: Path) -> None:
    principal = ENTRY.format(id="act", url="https://ok.test/a.pdf", supersedes="null")
    amendment = ENTRY.format(id="act-2021", url="https://ok.test/b.pdf", supersedes="null")
    path = write_registry(tmp_path, principal + amendment + "  amends: [act]\n")

    act, change = load_sources(path, ["ok.test"])

    assert change.amends == ["act"]
    assert act.amends == []
    assert change.supersedes is None


def test_new_file_is_stored_by_hash(tmp_path: Path) -> None:
    opener = FakeOpener(FakeResponse(PDF, {"ETag": '"abc"', "Last-Modified": "Mon"}))

    result = fetch_source(SOURCE, None, tmp_path, opener=opener)

    sha = hashlib.sha256(PDF).hexdigest()
    assert result.status == "new"
    assert result.entry.sha256 == sha
    assert result.entry.etag == '"abc"'
    assert raw_path(tmp_path, sha).read_bytes() == PDF
    assert opener.requests[0].get_header("User-agent", "").startswith("verity-rag")


def test_known_file_sends_conditional_headers_and_honors_304(tmp_path: Path) -> None:
    first = fetch_source(
        SOURCE, None, tmp_path, opener=FakeOpener(FakeResponse(PDF, {"ETag": '"abc"'}))
    )
    opener = FakeOpener(http_error(304))

    result = fetch_source(SOURCE, first.entry, tmp_path, opener=opener)

    assert result.status == "not_modified"
    assert result.entry == first.entry
    assert opener.requests[0].get_header("If-none-match") == '"abc"'


def test_no_conditional_headers_when_the_stored_file_is_missing(tmp_path: Path) -> None:
    previous = ManifestEntry("0" * 64, '"abc"', "Mon", "2026-01-01T00:00:00+00:00")
    opener = FakeOpener(FakeResponse(PDF))

    result = fetch_source(SOURCE, previous, tmp_path, opener=opener)

    assert opener.requests[0].get_header("If-none-match") is None
    assert result.status == "changed"


def test_same_bytes_keep_the_parse_fingerprint(tmp_path: Path) -> None:
    sha = hashlib.sha256(PDF).hexdigest()
    raw_path(tmp_path, sha).write_bytes(PDF)
    previous = ManifestEntry(sha, None, None, "2026-01-01T00:00:00+00:00", "fp-1")

    result = fetch_source(SOURCE, previous, tmp_path, opener=FakeOpener(FakeResponse(PDF)))

    assert result.status == "unchanged"
    assert result.entry.parsed_fingerprint == "fp-1"


def test_changed_bytes_drop_the_parse_fingerprint(tmp_path: Path) -> None:
    previous = ManifestEntry("0" * 64, None, None, "2026-01-01T00:00:00+00:00", "fp-1")

    result = fetch_source(SOURCE, previous, tmp_path, opener=FakeOpener(FakeResponse(PDF)))

    assert result.status == "changed"
    assert result.entry.parsed_fingerprint is None


def test_non_pdf_body_is_rejected(tmp_path: Path) -> None:
    opener = FakeOpener(FakeResponse(b"<html>Not found</html>"))

    with pytest.raises(FetchError, match="PDF"):
        fetch_source(SOURCE, None, tmp_path, opener=opener)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "error", [http_error(404), urllib.error.URLError("no route"), TimeoutError()]
)
def test_download_errors_become_fetch_errors(tmp_path: Path, error: Exception) -> None:
    with pytest.raises(FetchError, match="test-act"):
        fetch_source(SOURCE, None, tmp_path, opener=FakeOpener(error))


PINNED = SOURCE.model_copy(update={"sha256": hashlib.sha256(PDF).hexdigest()})


def test_pinned_source_without_a_saved_copy_is_downloaded_and_checked(tmp_path: Path) -> None:
    result = fetch_source(PINNED, None, tmp_path, opener=FakeOpener(FakeResponse(PDF)))

    assert result.status == "new"
    assert result.entry.sha256 == PINNED.sha256
    assert raw_path(tmp_path, result.entry.sha256).read_bytes() == PDF


def test_pinned_source_rejects_a_download_with_another_hash(tmp_path: Path) -> None:
    opener = FakeOpener(FakeResponse(b"%PDF-1.4 another edition"))

    with pytest.raises(FetchError, match="pins"):
        fetch_source(PINNED, None, tmp_path, opener=opener)
    assert list(tmp_path.iterdir()) == []


def test_pinned_source_moves_the_saved_copy_under_its_hash(tmp_path: Path) -> None:
    manual_path(tmp_path, "test-act").write_bytes(PDF)
    opener = FakeOpener()

    result = fetch_source(PINNED, None, tmp_path, opener=opener)

    assert result.status == "new"
    assert result.entry.sha256 == PINNED.sha256
    assert raw_path(tmp_path, result.entry.sha256).read_bytes() == PDF
    assert not manual_path(tmp_path, "test-act").exists()
    assert opener.requests == []


def test_pinned_source_rejects_a_copy_with_another_hash(tmp_path: Path) -> None:
    saved = manual_path(tmp_path, "test-act")
    saved.write_bytes(b"%PDF-1.4 another edition")

    with pytest.raises(FetchError, match="pins"):
        fetch_source(PINNED, None, tmp_path, opener=FakeOpener())
    assert saved.exists()


def test_pinned_source_already_stored_keeps_the_parse_fingerprint(tmp_path: Path) -> None:
    sha = hashlib.sha256(PDF).hexdigest()
    raw_path(tmp_path, sha).write_bytes(PDF)
    previous = ManifestEntry(sha, None, None, "2026-01-01T00:00:00+00:00", "fp-1")

    result = fetch_source(PINNED, previous, tmp_path, opener=FakeOpener())

    assert result.status == "unchanged"
    assert result.entry.parsed_fingerprint == "fp-1"


def test_registry_rejects_a_malformed_pin(tmp_path: Path) -> None:
    entry = ENTRY.format(id="a", url="https://ok.test/a.pdf", supersedes="null")
    path = write_registry(tmp_path, entry + '  sha256: "ABC"\n')

    with pytest.raises(ValueError, match="sha256"):
        load_sources(path, ["ok.test"])


def test_manifest_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    manifest = Manifest(path)
    manifest.entries["a"] = ManifestEntry("1" * 64, '"e"', "Mon", "2026-01-01T00:00:00+00:00")
    manifest.save()

    assert Manifest(path).entries == manifest.entries
