import json
from pathlib import Path

import httpx2
import pytest

from verity_rag.config import DEFAULT_CONFIG_PATH, PageStoreConfig, load_settings
from verity_rag.pages import LocalPages, PageStoreError, SupabasePages, upload_pages

CONFIG = load_settings(DEFAULT_CONFIG_PATH).api.pages
API = "http://localhost:8000/"


class Storage:
    """A fake Supabase Storage API that holds `leave-act/0001.webp`."""

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.status = 200

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.status != 200:
            return httpx2.Response(self.status, json={"message": "secret detail"})
        path = request.url.path
        if path.endswith("/bucket"):
            return httpx2.Response(409, json={"error": "Duplicate"})
        if "/object/sign/" in path and not path.endswith("leave-act/0001.webp"):
            return httpx2.Response(400, json={"error": "not_found"})
        if "/object/sign/" in path:
            signed = "/object/sign/page-images/leave-act/0001.webp?token=abc"
            return httpx2.Response(200, json={"signedURL": signed})
        return httpx2.Response(200, json={"Key": path})


@pytest.fixture
def storage() -> Storage:
    return Storage()


@pytest.fixture
def store(storage: Storage, monkeypatch: pytest.MonkeyPatch) -> SupabasePages:
    monkeypatch.setenv("SUPABASE_URL", "https://project.example/")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-key")
    return SupabasePages(CONFIG, "webp", httpx2.Client(transport=httpx2.MockTransport(storage)))


def test_a_page_gets_a_short_lived_signed_link(store: SupabasePages, storage: Storage) -> None:
    link = store.link("leave-act", 1, API)

    assert link == (
        "https://project.example/storage/v1/object/sign/page-images/leave-act/0001.webp?token=abc"
    )
    assert json.loads(storage.requests[0].content) == {"expiresIn": CONFIG.url_ttl_s}
    assert "test-key" not in link


def test_a_missing_image_has_no_link(store: SupabasePages) -> None:
    assert store.link("leave-act", 2, API) is None


def test_a_storage_failure_does_not_repeat_its_details(
    store: SupabasePages, storage: Storage
) -> None:
    storage.status = 500

    with pytest.raises(PageStoreError, match=r"^Storage answered 500$"):
        store.link("leave-act", 1, API)


def test_the_supabase_store_needs_its_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)

    with pytest.raises(PageStoreError, match="SUPABASE_SECRET_KEY"):
        SupabasePages(PageStoreConfig.model_validate(CONFIG.model_dump()), "webp")


def test_uploading_replaces_the_images_of_the_named_documents(
    store: SupabasePages, storage: Storage, tmp_path: Path
) -> None:
    for name in ("leave-act/0001.webp", "leave-act/0002.webp", "retired-act/0001.webp"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes(b"image")

    assert upload_pages(store, tmp_path, ["leave-act"]) == 2

    uploads = [request for request in storage.requests if "/object/" in request.url.path]
    assert [request.url.path.rsplit("/", 2)[1:] for request in uploads] == [
        ["leave-act", "0001.webp"],
        ["leave-act", "0002.webp"],
    ]
    assert {request.headers["x-upsert"] for request in uploads} == {"true"}


def test_local_pages_link_to_the_api_itself(tmp_path: Path) -> None:
    (tmp_path / "leave-act").mkdir()
    (tmp_path / "leave-act/0001.webp").write_bytes(b"image")
    store = LocalPages(tmp_path, "webp")

    assert store.link("leave-act", 1, API) == (
        "http://localhost:8000/page-images/leave-act/0001.webp"
    )
    assert store.link("leave-act", 2, API) is None
