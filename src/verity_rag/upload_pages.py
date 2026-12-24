"""`python -m verity_rag.upload_pages` (`make upload-pages`): copy the page images of the
corpus to the private Supabase Storage bucket. Safe to repeat: images are replaced."""

import logging
import sys
from pathlib import Path

from verity_rag.config import DEFAULT_CONFIG_PATH, load_settings
from verity_rag.ingest.fetch import load_sources
from verity_rag.pages import SupabasePages, upload_pages


def main() -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = load_settings(DEFAULT_CONFIG_PATH)
    ingest = settings.ingest
    sources = load_sources(ingest.sources, ingest.allowed_hosts)
    store = SupabasePages(settings.api.pages, ingest.page_images.format)
    try:
        count = upload_pages(
            store, Path(ingest.data_dir) / "pages", [source.id for source in sources]
        )
    finally:
        store.close()
    logging.getLogger(__name__).info("Uploaded %d page images", count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
