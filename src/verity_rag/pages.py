"""Page images for the citation viewer (docs/design.md §8.9): a private Supabase Storage
bucket behind short-lived signed links, or the local folder during development."""

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx2

from verity_rag.config import PageStoreConfig

SUPABASE_URL_ENV = "SUPABASE_URL"
SUPABASE_KEY_ENV = "SUPABASE_SECRET_KEY"
LOCAL_ROUTE = "/page-images"


class PageStoreError(RuntimeError):
    """The store can't be reached, or refused the request."""


class PageStore(Protocol):
    """Where page images are kept."""

    def link(self, document_id: str, page: int, base_url: str) -> str | None:
        """A link to the image that works for a short time; None when there is no image."""
        ...

    def close(self) -> None: ...


def image_name(document_id: str, page: int, extension: str) -> str:
    """Where ingestion saves the image, below `data/pages/`."""
    return f"{document_id}/{page:04d}.{extension}"


class LocalPages:
    """`data/pages/`, served by the API itself at `LOCAL_ROUTE`. Development only: the
    links are neither signed nor short-lived."""

    def __init__(self, folder: Path, extension: str) -> None:
        self.folder = folder
        self._extension = extension

    def link(self, document_id: str, page: int, base_url: str) -> str | None:
        name = image_name(document_id, page, self._extension)
        if not (self.folder / name).is_file():
            return None
        return f"{base_url.rstrip('/')}{LOCAL_ROUTE}/{name}"

    def close(self) -> None:
        pass


class SupabasePages:
    """A private bucket. The secret key stays on the server; browsers get signed links."""

    def __init__(
        self, config: PageStoreConfig, extension: str, http_client: httpx2.Client | None = None
    ) -> None:
        url, key = os.environ.get(SUPABASE_URL_ENV, ""), os.environ.get(SUPABASE_KEY_ENV, "")
        if not url or not key:
            raise PageStoreError(f"Set {SUPABASE_URL_ENV} and {SUPABASE_KEY_ENV} (.env.example)")
        self._storage = f"{url.rstrip('/')}/storage/v1"
        self._headers = {"apikey": key, "Authorization": f"Bearer {key}"}
        self._config = config
        self._extension = extension
        self._http = http_client or httpx2.Client(timeout=config.timeout_s)

    def link(self, document_id: str, page: int, base_url: str) -> str | None:
        path = f"{self._config.bucket}/{image_name(document_id, page, self._extension)}"
        response = self._post(f"/object/sign/{quote(path)}", {"expiresIn": self._config.url_ttl_s})
        if response.status_code in {400, 404}:  # Storage answers 400 for a missing object
            return None
        _check(response)
        return f"{self._storage}{response.json()['signedURL']}"

    def create_bucket(self) -> None:
        """Create the private bucket unless it exists."""
        name = self._config.bucket
        response = self._post("/bucket", {"id": name, "name": name, "public": False})
        if response.status_code not in {400, 409}:  # it exists already
            _check(response)

    def upload(self, name: str, content: bytes) -> None:
        """Store one image, replacing an earlier one."""
        url = f"{self._storage}/object/{quote(f'{self._config.bucket}/{name}')}"
        headers = {
            **self._headers,
            "Content-Type": f"image/{self._extension}",
            "x-upsert": "true",
        }
        try:
            response = self._http.post(url, content=content, headers=headers)
        except httpx2.HTTPError as error:
            raise PageStoreError(f"Storage unreachable: {type(error).__name__}") from error
        _check(response)

    def close(self) -> None:
        self._http.close()

    def _post(self, path: str, body: dict[str, object]) -> httpx2.Response:
        try:
            return self._http.post(f"{self._storage}{path}", json=body, headers=self._headers)
        except httpx2.HTTPError as error:
            raise PageStoreError(f"Storage unreachable: {type(error).__name__}") from error


def page_store(config: PageStoreConfig, folder: Path, extension: str) -> PageStore:
    """The configured store."""
    if config.kind == "local":
        return LocalPages(folder, extension)
    return SupabasePages(config, extension)


def upload_pages(store: SupabasePages, folder: Path, documents: Sequence[str]) -> int:
    """Upload the page images of these documents; returns how many."""
    store.create_bucket()
    count = 0
    for document_id in documents:
        for path in sorted((folder / document_id).glob("*")):
            store.upload(f"{document_id}/{path.name}", path.read_bytes())
            count += 1
    return count


def _check(response: httpx2.Response) -> None:
    if response.is_error:
        raise PageStoreError(f"Storage answered {response.status_code}")
