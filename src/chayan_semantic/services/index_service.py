"""Updates the search index: website database in, published snapshot out."""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime

from chayan_semantic.config import ConfigurationError, Settings
from chayan_semantic.modules.documents import Document
from chayan_semantic.modules.embedding import Embedder
from chayan_semantic.modules.indexing import EmptySourceError, build_snapshot
from chayan_semantic.modules.snapshot import Snapshot, SnapshotError
from chayan_semantic.services.database import read_documents
from chayan_semantic.services.site_pages import SITE_PAGE_KINDS, SitePagesError, read_site_pages
from chayan_semantic.services.snapshot_store import (
    SnapshotStore,
    create_store,
    load_snapshot,
    newest_name,
    publish,
)

__all__ = ["EmptySourceError", "index_website", "update_index"]

logger = logging.getLogger(__name__)


def index_website(settings: Settings, embedder: Embedder) -> str | None:
    """Publishes the current website content and returns the snapshot name, or None when nothing changed."""
    database_url = settings.source_database_url.get_secret_value()
    if not database_url:
        raise ConfigurationError("Set SOURCE_DATABASE_URL to the website's DATABASE_URL")
    read_at = datetime.now(UTC)
    posts = read_documents(database_url, settings.max_feed_jobs)
    if not posts:
        raise EmptySourceError("The database returned no public content, so the current index was kept")
    store = create_store(settings)
    return update_index(store, embedder, posts + _site_pages(settings.site_url, store), read_at)


def update_index(
    store: SnapshotStore, embedder: Embedder, documents: Sequence[Document], read_at: datetime
) -> str | None:
    """Publishes a snapshot and returns its name, or None when nothing changed."""
    previous = _previous_snapshot(store)
    snapshot = build_snapshot(documents, previous, embedder, read_at)
    if previous and previous.content_hash() == snapshot.content_hash():
        return None
    return publish(store, snapshot)


def _site_pages(site_url: str, store: SnapshotStore) -> list[Document]:
    if not site_url:
        return []
    try:
        return read_site_pages(site_url)
    except SitePagesError:
        logger.warning("Keeping the guides and tools of the current index", exc_info=True)
        previous = _previous_snapshot(store)
        return [d for d in previous.documents if d.kind in SITE_PAGE_KINDS] if previous else []


def _previous_snapshot(store: SnapshotStore) -> Snapshot | None:
    name = newest_name(store)
    if name is None:
        return None
    try:
        return load_snapshot(store, name)
    except SnapshotError:
        logger.warning("Rebuilding from scratch: %s cannot be read", name, exc_info=True)
        return None
