"""Answers searches from the newest stored snapshot."""

import logging
import threading
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

from chayan_semantic.modules.documents import Kind
from chayan_semantic.modules.embedding import Embedder
from chayan_semantic.modules.engine import Hit, SearchEngine, SearchRequest, SearchResult, Sort
from chayan_semantic.services.snapshot_store import SnapshotStore, load_snapshot, newest_name

__all__ = [
    "DocumentNotFoundError",
    "Hit",
    "IndexNotReadyError",
    "IndexStatus",
    "Kind",
    "SearchAnswer",
    "SearchRequest",
    "SearchService",
    "Sort",
]

logger = logging.getLogger(__name__)


class IndexNotReadyError(Exception):
    pass


class DocumentNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class IndexStatus:
    documents: int
    indexed_at: datetime


@dataclass(frozen=True)
class SearchAnswer:
    indexed_at: datetime
    result: SearchResult


class SearchService:
    """Swaps the engine whole when a newer snapshot appears, so requests never see half an index."""

    def __init__(self, store: SnapshotStore, embedder: Embedder) -> None:
        self._store = store
        self._embedder = embedder
        self._name: str | None = None
        self._loaded_engine: SearchEngine | None = None

    def search(self, request: SearchRequest) -> SearchAnswer:
        engine = self._engine()
        return SearchAnswer(engine.indexed_at, engine.search(request))

    def related(self, kind: Kind, document_id: str, limit: int, among: Collection[Kind] = ()) -> list[Hit]:
        engine = self._engine()
        try:
            return engine.related(kind, document_id, limit, among)
        except KeyError:
            raise DocumentNotFoundError(f"No {kind} {document_id} in the index") from None

    def status(self) -> IndexStatus:
        engine = self._engine()
        return IndexStatus(len(engine), engine.indexed_at)

    @contextmanager
    def kept_fresh(self, interval_seconds: float) -> Iterator[None]:
        stopped = threading.Event()
        self.refresh_or_keep_current()
        threading.Thread(target=self._keep_fresh, args=(stopped, interval_seconds), daemon=True).start()
        try:
            yield
        finally:
            stopped.set()

    def refresh_or_keep_current(self) -> None:
        try:
            self.refresh()
        except Exception:
            logger.exception("Could not load a newer index, still serving %s", self._name)

    def refresh(self) -> None:
        name = newest_name(self._store)
        if name is None or name == self._name:
            return
        engine = SearchEngine(load_snapshot(self._store, name), self._embedder)
        self._loaded_engine = engine
        self._name = name
        logger.info("Serving %s with %d documents", name, len(engine))

    def _keep_fresh(self, stopped: threading.Event, interval_seconds: float) -> None:
        while not stopped.wait(interval_seconds):
            self.refresh_or_keep_current()

    def _engine(self) -> SearchEngine:
        if self._loaded_engine is None:
            raise IndexNotReadyError("No search index has been loaded yet")
        return self._loaded_engine
