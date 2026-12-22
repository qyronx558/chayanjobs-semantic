"""From a row in the website's database to an answer over HTTP, without the language model."""

from pathlib import Path

from fastapi.testclient import TestClient

from chayan_semantic.api.app import create_app
from chayan_semantic.config import Settings
from chayan_semantic.services.index_service import index_website
from chayan_semantic.services.search_service import SearchService
from chayan_semantic.services.snapshot_store import create_store
from tests.postgres import Website
from tests.support import WordEmbedder


def test_an_approved_post_is_found_and_a_pending_one_is_not(
    website: Website, tmp_path: Path, embedder: WordEmbedder
) -> None:
    website.add("Job", "public", title="Surveyor vacancy")
    website.add("Job", "secret", title="Surveyor vacancy", moderation="PENDING")
    for number in range(12):
        website.add("BlogPost", f"filler{number}", title=f"filler{number} notice{number}")
    settings = Settings(
        _env_file=None, source_database_url=website.url, index_dir=tmp_path, allow_anonymous=True
    )
    index_website(settings, embedder)
    service = SearchService(create_store(settings), embedder)
    with TestClient(create_app(settings, service)) as client:
        hits = client.get("/v1/search?q=surveyor").json()["hits"]
        assert [hit["id"] for hit in hits] == ["public"]
        assert client.get("/v1/related/job/secret").status_code == 404
