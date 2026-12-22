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
    documents = read_documents(database_url, settings.max_feed_jobs)
    return update_index(create_store(settings), embedder, documents, read_at)


def update_index(
    store: SnapshotStore, embedder: Embedder, documents: Sequence[Document], read_at: datetime
) -> str | None:
    """Publishes a snapshot and returns its name, or None when nothing changed."""
    previous = _previous_snapshot(store)
    snapshot = build_snapshot(documents, previous, embedder, read_at)
    if previous and previous.content_hash() == snapshot.content_hash():
        return None
    return publish(store, snapshot)


def _previous_snapshot(store: SnapshotStore) -> Snapshot | None:
    name = newest_name(store)
    if name is None:
        return None
    try:
        return load_snapshot(store, name)
    except SnapshotError:
        logger.warning("Rebuilding from scratch: %s cannot be read", name, exc_info=True)
        return None
