from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chayan_semantic.api.app import create_app
from chayan_semantic.config import ConfigurationError, Settings
from chayan_semantic.modules.documents import Kind
from chayan_semantic.services.index_service import update_index
from chayan_semantic.services.search_service import SearchService
from chayan_semantic.services.snapshot_store import DirectoryStore
from tests.support import NOW, WordEmbedder, document

FILLER = [document(f"filler{i}", f"Filler{i} notice{i}", Kind.BLOG) for i in range(12)]
RAILWAY = document("a", "Railway Technician", url="/apply/railway-technician")
KEY = {"Authorization": "Bearer second"}


@pytest.fixture
def store(tmp_path: Path) -> DirectoryStore:
    return DirectoryStore(tmp_path)


def test_a_search_returns_ranked_ids_with_the_index_time(
    settings: Settings, store: DirectoryStore, embedder: WordEmbedder
) -> None:
    update_index(store, embedder, [RAILWAY, *FILLER], NOW)
    with TestClient(create_app(settings, SearchService(store, embedder))) as client:
        body = client.get("/v1/search", params={"q": "railway", "kind": "job"}, headers=KEY).json()
        health = client.get("/healthz").json()
    assert body["total"] == body["facets"]["job"] == 1
    assert body["hits"][0]["id"] == "a"
    assert body["hits"][0]["url"] == "/apply/railway-technician"
    assert body["indexed_at"] == health["indexed_at"] == "2026-12-20T00:00:00Z"
    assert health["documents"] == 13


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "second"}])
def test_requests_without_a_valid_key_are_refused(
    headers: dict[str, str], settings: Settings, store: DirectoryStore, embedder: WordEmbedder
) -> None:
    with TestClient(create_app(settings, SearchService(store, embedder))) as client:
        assert client.get("/v1/search?q=a", headers=headers).status_code == 401


@pytest.mark.parametrize(
    "query", ["", "q=a&limit=0", "q=a&limit=101", "q=a&offset=-1", "q=a&since=2026-01-01T00:00"]
)
def test_invalid_requests_are_refused(
    query: str, settings: Settings, store: DirectoryStore, embedder: WordEmbedder
) -> None:
    with TestClient(create_app(settings, SearchService(store, embedder))) as client:
        assert client.get(f"/v1/search?{query}", headers=KEY).status_code == 422


def test_an_unknown_document_has_no_related_page(
    settings: Settings, store: DirectoryStore, embedder: WordEmbedder
) -> None:
    update_index(store, embedder, [RAILWAY], NOW)
    with TestClient(create_app(settings, SearchService(store, embedder))) as client:
        assert client.get("/v1/related/job/missing", headers=KEY).status_code == 404
        assert client.get("/v1/related/job/a", headers=KEY).json() == {"hits": []}


def test_the_service_is_unavailable_until_an_index_exists(
    settings: Settings, store: DirectoryStore, embedder: WordEmbedder
) -> None:
    with TestClient(create_app(settings, SearchService(store, embedder))) as client:
        assert client.get("/healthz").status_code == 503


def test_a_newer_index_is_picked_up_and_a_damaged_one_is_ignored(
    store: DirectoryStore, embedder: WordEmbedder
) -> None:
    update_index(store, embedder, [RAILWAY], NOW)
    service = SearchService(store, embedder)
    service.refresh_or_keep_current()
    newer = update_index(store, embedder, [RAILWAY, *FILLER], NOW + timedelta(hours=1))
    service.refresh_or_keep_current()
    assert service.status().documents == 13
    store.write(newer.replace("snapshot-2026", "snapshot-2027"), b"damaged")
    service.refresh_or_keep_current()
    assert service.status().documents == 13


def test_the_service_does_not_start_open_by_accident(store: DirectoryStore, embedder: WordEmbedder) -> None:
    with pytest.raises(ConfigurationError):
        create_app(
            Settings(_env_file=None, api_keys=" , ", allow_anonymous=False), SearchService(store, embedder)
        )
