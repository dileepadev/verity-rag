"""Source registry and fetcher: download, SHA-256, store by hash, skip unchanged (design §8.1)."""

import hashlib
import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal, Protocol
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field

USER_AGENT = "verity-rag-fetcher/0.1"


class Source(BaseModel):
    """One document in `corpus/sources.yaml`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    title: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    url: str
    language: str = Field(pattern=r"^[a-z]{2}$")
    version_label: str | None = None
    effective_date: date | None = None
    supersedes: str | None = None
    amends: list[str] = Field(default_factory=list)  # documents this one changes in part
    license: str = Field(min_length=1)
    # Pinned: whatever is downloaded, or saved by hand (see `manual_path`), must have this hash.
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class SourceRegistryError(ValueError):
    """`sources.yaml` breaks a rule: duplicate IDs, a bad URL, or an unknown `supersedes`
    or `amends` ID."""


class FetchError(RuntimeError):
    """A download failed or did not return a PDF."""


def load_sources(path: Path, allowed_hosts: Sequence[str]) -> list[Source]:
    """Read and validate the source registry."""
    with path.open(encoding="utf-8") as registry:
        sources = [Source.model_validate(item) for item in yaml.safe_load(registry)]
    ids = [source.id for source in sources]
    duplicates = sorted({source_id for source_id in ids if ids.count(source_id) > 1})
    if duplicates:
        raise SourceRegistryError(f"Duplicate source IDs: {duplicates}")
    for source in sources:
        url = urlparse(source.url)
        if url.scheme != "https" or url.hostname not in allowed_hosts:
            raise SourceRegistryError(f"{source.id}: URL must be https on {list(allowed_hosts)}")
        if source.supersedes is not None and source.supersedes not in ids:
            raise SourceRegistryError(f"{source.id}: supersedes unknown ID {source.supersedes!r}")
        unknown = [
            amended for amended in source.amends if amended not in ids or amended == source.id
        ]
        if unknown:
            raise SourceRegistryError(f"{source.id}: amends unknown or own ID {unknown}")
    return sources


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    """What we know about one source's current file."""

    sha256: str
    etag: str | None
    last_modified: str | None
    fetched_at: str
    parsed_fingerprint: str | None = None  # parser settings of the last parse


class Manifest:
    """`data/manifest.json`: one entry per source ID."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.entries: dict[str, ManifestEntry] = {}
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            self.entries = {key: ManifestEntry(**value) for key, value in data.items()}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {key: asdict(entry) for key, entry in sorted(self.entries.items())}
        _write_atomic(self.path, json.dumps(data, indent=2).encode("utf-8"))


class Response(Protocol):
    """The part of an HTTP response the fetcher uses."""

    status: int

    def read(self) -> bytes: ...

    def getheader(self, name: str) -> str | None: ...


Opener = Callable[[urllib.request.Request, float], Response]


def urllib_opener(request: urllib.request.Request, timeout: float) -> Response:
    """The real opener; a 304 comes back as `HTTPError` from urllib."""
    response: Response = urllib.request.urlopen(request, timeout=timeout)
    return response


FetchStatus = Literal["new", "changed", "unchanged", "not_modified"]


@dataclass(frozen=True, slots=True)
class FetchResult:
    source_id: str
    status: FetchStatus
    entry: ManifestEntry


def raw_path(raw_dir: Path, sha256: str) -> Path:
    return raw_dir / f"{sha256}.pdf"


def manual_path(raw_dir: Path, source_id: str) -> Path:
    """Where the maintainer saves the PDF of a pinned source that can't be downloaded."""
    return raw_dir / f"{source_id}.pdf"


def fetch_source(
    source: Source,
    previous: ManifestEntry | None,
    raw_dir: Path,
    *,
    opener: Opener = urllib_opener,
    timeout: float = 60.0,
) -> FetchResult:
    """Download one source unless the server says it hasn't changed (`304`).

    A pinned source is downloaded only while there is no saved copy, and either one
    must have the pinned hash.
    """
    if source.sha256 is not None and _saved_copy(source.id, source.sha256, raw_dir):
        return check_pinned(source, source.sha256, previous, raw_dir)
    request = urllib.request.Request(source.url, headers={"User-Agent": USER_AGENT})
    have_file = previous is not None and raw_path(raw_dir, previous.sha256).is_file()
    if previous is not None and have_file:
        if previous.etag:
            request.add_header("If-None-Match", previous.etag)
        if previous.last_modified:
            request.add_header("If-Modified-Since", previous.last_modified)
    try:
        response = opener(request, timeout)
    except urllib.error.HTTPError as error:
        if error.code == 304 and previous is not None and have_file:
            return FetchResult(source.id, "not_modified", previous)
        raise FetchError(f"{source.id}: HTTP {error.code} from {source.url}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise FetchError(f"{source.id}: download failed: {error}") from error

    body = response.read()
    if not body.startswith(b"%PDF-"):
        raise FetchError(f"{source.id}: {source.url} did not return a PDF")
    sha256 = hashlib.sha256(body).hexdigest()
    if source.sha256 is not None and sha256 != source.sha256:
        raise FetchError(
            f"{source.id}: {source.url} has SHA-256 {sha256}; sources.yaml pins {source.sha256}"
        )
    path = raw_path(raw_dir, sha256)
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(path, body)
    entry = ManifestEntry(
        sha256=sha256,
        etag=response.getheader("ETag"),
        last_modified=response.getheader("Last-Modified"),
        fetched_at=_now(),
    )
    return _result(source.id, previous, entry)


def _saved_copy(source_id: str, pinned: str, raw_dir: Path) -> bool:
    return raw_path(raw_dir, pinned).is_file() or manual_path(raw_dir, source_id).is_file()


def check_pinned(
    source: Source, pinned: str, previous: ManifestEntry | None, raw_dir: Path
) -> FetchResult:
    """Check a pinned source's saved PDF against its SHA-256 and store it under that hash."""
    stored = raw_path(raw_dir, pinned)
    saved = manual_path(raw_dir, source.id)
    path = stored if stored.is_file() else saved
    body = path.read_bytes()
    sha256 = hashlib.sha256(body).hexdigest()
    if sha256 != pinned:
        raise FetchError(f"{source.id}: {path} has SHA-256 {sha256}; sources.yaml pins {pinned}")
    if not body.startswith(b"%PDF-"):
        raise FetchError(f"{source.id}: {path} is not a PDF")
    if path == saved:
        os.replace(saved, stored)
    entry = ManifestEntry(sha256=pinned, etag=None, last_modified=None, fetched_at=_now())
    return _result(source.id, previous, entry)


def _result(source_id: str, previous: ManifestEntry | None, entry: ManifestEntry) -> FetchResult:
    if previous is None:
        return FetchResult(source_id, "new", entry)
    if previous.sha256 == entry.sha256:
        kept = replace(entry, parsed_fingerprint=previous.parsed_fingerprint)
        return FetchResult(source_id, "unchanged", kept)
    return FetchResult(source_id, "changed", entry)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _write_atomic(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
