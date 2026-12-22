import threading
from datetime import timedelta

import pytest

from chayan_semantic.services.index_service import update_index
from chayan_semantic.services.search_service import (
    DocumentNotFoundError,
    IndexNotReadyError,
    Kind,
    SearchRequest,
    SearchService,
)
from tests.support import NOW, MemoryStore, WordEmbedder, document, fillers

RAILWAY = document("a", "Railway Technician")
WAIT_SECONDS = 10


@pytest.fixture
def service(memory_store: MemoryStore, embedder: WordEmbedder) -> SearchService:
    update_index(memory_store, embedder, [RAILWAY, *fillers()], NOW)
    service = SearchService(memory_store, embedder)
    service.refresh()
    return service


def test_an_answer_carries_the_time_of_its_index(service: SearchService) -> None:
    answer = service.search(SearchRequest("railway"))
    assert answer.indexed_at == NOW
    assert [hit.document for hit in answer.result.hits] == [RAILWAY]


def test_nothing_can_be_answered_before_an_index_is_loaded(
    memory_store: MemoryStore, embedder: WordEmbedder
) -> None:
    service = SearchService(memory_store, embedder)
    service.refresh()
    for ask in (
        service.status,
        lambda: service.search(SearchRequest("railway")),
        lambda: service.related(Kind.JOB, "a", 5),
    ):
        with pytest.raises(IndexNotReadyError):
            ask()


def test_related_to_an_unknown_document_is_an_error_that_names_it(service: SearchService) -> None:
    with pytest.raises(DocumentNotFoundError, match="No job missing in the index"):
        service.related(Kind.JOB, "missing", 5)


def test_the_same_snapshot_is_not_read_twice(
    service: SearchService, memory_store: MemoryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(memory_store, "read", lambda name: pytest.fail(f"read {name} again"))
    service.refresh()


def test_an_unreachable_store_keeps_the_current_index(
    service: SearchService, memory_store: MemoryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreachable() -> list[str]:
        raise ConnectionError

    monkeypatch.setattr(memory_store, "names", unreachable)
    service.refresh_or_keep_current()
    assert service.status().documents == 13


def test_an_index_from_another_model_is_not_served(service: SearchService, memory_store: MemoryStore) -> None:
    other = WordEmbedder()
    other.model_id = "other"
    update_index(memory_store, other, [RAILWAY], NOW + timedelta(hours=1))
    service.refresh_or_keep_current()
    assert service.status().documents == 13


def test_newer_snapshots_are_loaded_in_the_background_until_the_end(
    memory_store: MemoryStore, embedder: WordEmbedder, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = SearchService(memory_store, embedder)
    refresh = service.refresh
    loaded = threading.Event()

    def refresh_and_report() -> None:
        refresh()
        if memory_store.files:
            loaded.set()

    monkeypatch.setattr(service, "refresh", refresh_and_report)
    threads_before = set(threading.enumerate())
    with service.kept_fresh(interval_seconds=0.01):
        (background,) = set(threading.enumerate()) - threads_before
        update_index(memory_store, embedder, [RAILWAY], NOW)
        assert loaded.wait(WAIT_SECONDS)
        assert service.status().documents == 1
    background.join(WAIT_SECONDS)
    assert not background.is_alive()
