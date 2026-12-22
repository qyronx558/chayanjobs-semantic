from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from chayan_semantic.config import Settings
from chayan_semantic.modules.snapshot import SnapshotError
from chayan_semantic.services.snapshot_store import (
    SNAPSHOTS_KEPT,
    DirectoryStore,
    GitHubReleaseStore,
    SnapshotStore,
    create_store,
    load_snapshot,
    newest_name,
    publish,
)
from tests.support import NOW, FakeGitHub, WordEmbedder, document, snapshot_of

SNAPSHOT = snapshot_of([document("a", "Railway")], WordEmbedder())


@pytest.fixture(params=["directory", "github"])
def store(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[SnapshotStore]:
    if request.param == "directory":
        yield DirectoryStore(tmp_path / "not" / "yet" / "there")
    else:
        yield GitHubReleaseStore("owner/repo", "token", transport=httpx.MockTransport(FakeGitHub()))


def test_a_new_store_is_empty(store: SnapshotStore) -> None:
    assert store.names() == []
    assert newest_name(store) is None


def test_a_published_snapshot_can_be_loaded_and_deleted(store: SnapshotStore) -> None:
    name = publish(store, SNAPSHOT)
    assert newest_name(store) == name
    assert load_snapshot(store, name).documents == SNAPSHOT.documents
    store.delete(name)
    assert store.names() == []


def test_only_the_newest_snapshots_are_kept(store: SnapshotStore, embedder: WordEmbedder) -> None:
    names = []
    for hour in range(SNAPSHOTS_KEPT + 2):
        snapshot = type(SNAPSHOT)(
            SNAPSHOT.documents, SNAPSHOT.vectors, embedder.model_id, NOW + timedelta(hours=hour)
        )
        names.append(publish(store, snapshot))
    assert sorted(store.names()) == names[-SNAPSHOTS_KEPT:]


def test_a_damaged_snapshot_is_refused(store: SnapshotStore) -> None:
    name = publish(store, SNAPSHOT)
    store.delete(name)
    store.write(name, b"damaged")
    with pytest.raises(SnapshotError):
        load_snapshot(store, name)


def test_half_written_and_foreign_files_are_not_snapshots(tmp_path: Path) -> None:
    (tmp_path / "snapshot-1.zip.partial").write_bytes(b"")
    (tmp_path / "notes.txt").write_bytes(b"")
    assert DirectoryStore(tmp_path).names() == []


def test_unfinished_and_foreign_release_assets_are_not_snapshots() -> None:
    assets = [
        {"id": 1, "name": "snapshot-1.zip", "state": "starter"},
        {"id": 2, "name": "notes.zip", "state": "uploaded"},
        {"id": 3, "name": "snapshot-3.zip", "state": "uploaded"},
    ]
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"id": 1, "assets": assets}))
    assert GitHubReleaseStore("owner/repo", "", transport=transport).names() == ["snapshot-3.zip"]


@pytest.mark.parametrize(("token", "expected"), [("secret", "Bearer secret"), ("", None)])
def test_a_token_is_only_sent_when_there_is_one(token: str, expected: str | None) -> None:
    sent: list[str | None] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request.headers.get("authorization"))
        return httpx.Response(404)

    GitHubReleaseStore("owner/repo", token, transport=httpx.MockTransport(answer)).names()
    assert sent == [expected]


@pytest.mark.parametrize("status", [401, 403, 500])
def test_a_github_failure_is_not_mistaken_for_an_empty_store(status: int) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(status))
    with pytest.raises(httpx.HTTPStatusError):
        GitHubReleaseStore("owner/repo", "token", transport=transport).names()


def test_the_settings_decide_where_snapshots_live(tmp_path: Path) -> None:
    local = Settings(_env_file=None, index_dir=tmp_path, index_github_repo="")
    remote = Settings(_env_file=None, index_github_repo="owner/repo")
    assert isinstance(create_store(local), DirectoryStore)
    assert isinstance(create_store(remote), GitHubReleaseStore)
