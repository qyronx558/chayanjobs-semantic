from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from chayan_semantic.config import ConfigurationError, Settings
from chayan_semantic.services import index_service
from chayan_semantic.services.index_service import EmptySourceError, index_website, update_index
from chayan_semantic.services.snapshot_store import DirectoryStore, load_snapshot, newest_name
from tests.support import NOW, MemoryStore, WordEmbedder, document

DOCUMENTS = [document("a", "Railway", closes_at=NOW), document("b", "बैंक")]


@pytest.fixture
def store(memory_store: MemoryStore) -> MemoryStore:
    return memory_store


def test_only_changed_documents_are_embedded_again(store: MemoryStore, embedder: WordEmbedder) -> None:
    update_index(store, embedder, DOCUMENTS, NOW)
    embedder.embedded.clear()
    changed = [DOCUMENTS[0], replace(DOCUMENTS[1], title="Bank clerk")]
    name = update_index(store, embedder, changed, NOW + timedelta(hours=6))
    assert embedder.embedded == ["Bank clerk"]
    assert load_snapshot(store, name).documents == changed


def test_nothing_is_published_when_nothing_changed(store: MemoryStore, embedder: WordEmbedder) -> None:
    name = update_index(store, embedder, DOCUMENTS, NOW)
    assert update_index(store, embedder, DOCUMENTS, NOW + timedelta(hours=6)) is None
    assert newest_name(store) == name


def test_an_empty_database_never_replaces_the_index(store: MemoryStore, embedder: WordEmbedder) -> None:
    name = update_index(store, embedder, DOCUMENTS, NOW)
    with pytest.raises(EmptySourceError):
        update_index(store, embedder, [], NOW + timedelta(hours=6))
    assert newest_name(store) == name


def test_a_damaged_index_is_rebuilt(store: MemoryStore, embedder: WordEmbedder) -> None:
    store.write(update_index(store, embedder, DOCUMENTS, NOW), b"damaged")
    name = update_index(store, embedder, DOCUMENTS, NOW + timedelta(hours=6))
    assert load_snapshot(store, name).documents == DOCUMENTS


def test_an_index_from_another_model_is_embedded_again(store: MemoryStore, embedder: WordEmbedder) -> None:
    update_index(store, embedder, DOCUMENTS, NOW)
    other = WordEmbedder()
    other.model_id = "other"
    name = update_index(store, other, DOCUMENTS, NOW + timedelta(hours=6))
    assert len(other.embedded) == len(DOCUMENTS)
    assert load_snapshot(store, name).model_id == "other"


def test_a_removed_post_leaves_the_index(store: MemoryStore, embedder: WordEmbedder) -> None:
    update_index(store, embedder, DOCUMENTS, NOW)
    name = update_index(store, embedder, DOCUMENTS[:1], NOW + timedelta(hours=6))
    assert load_snapshot(store, name).documents == DOCUMENTS[:1]


def test_indexing_the_website_needs_a_database_url(embedder: WordEmbedder) -> None:
    with pytest.raises(ConfigurationError, match="SOURCE_DATABASE_URL"):
        index_website(Settings(_env_file=None, source_database_url=""), embedder)


def test_the_website_content_is_published_with_the_time_it_was_read(
    tmp_path, monkeypatch: pytest.MonkeyPatch, embedder: WordEmbedder
) -> None:
    asked: list[tuple[str, int]] = []

    def read(url: str, max_feed_jobs: int) -> list:
        asked.append((url, max_feed_jobs))
        return DOCUMENTS

    monkeypatch.setattr(index_service, "read_documents", read)
    settings = Settings(
        _env_file=None, source_database_url="postgresql://db", max_feed_jobs=7, index_dir=tmp_path
    )
    before = datetime.now(NOW.tzinfo)
    name = index_website(settings, embedder)
    snapshot = load_snapshot(DirectoryStore(tmp_path), name)
    assert asked == [("postgresql://db", 7)]
    assert snapshot.documents == DOCUMENTS
    assert before <= snapshot.created_at <= datetime.now(NOW.tzinfo)
