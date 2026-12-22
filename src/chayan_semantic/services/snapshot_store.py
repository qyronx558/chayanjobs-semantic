"""Where snapshots live. Names sort by creation time, so the newest name is the current index."""

from pathlib import Path
from typing import Any, Protocol

import httpx

from chayan_semantic.config import Settings
from chayan_semantic.modules.snapshot import Snapshot
from chayan_semantic.services.snapshot_file import (
    decode_snapshot,
    encode_snapshot,
    snapshot_name,
    verify_checksum,
)

SNAPSHOTS_KEPT = 3
RELEASE_TAG = "index"
GITHUB_API = "https://api.github.com"
GITHUB_UPLOADS = "https://uploads.github.com"
TRANSFER_TIMEOUT_SECONDS = 120


class SnapshotStore(Protocol):
    def names(self) -> list[str]: ...

    def read(self, name: str) -> bytes: ...

    def write(self, name: str, content: bytes) -> None: ...

    def delete(self, name: str) -> None: ...


def newest_name(store: SnapshotStore) -> str | None:
    return max(store.names(), default=None)


def load_snapshot(store: SnapshotStore, name: str) -> Snapshot:
    content = store.read(name)
    verify_checksum(name, content)
    return decode_snapshot(content)


def publish(store: SnapshotStore, snapshot: Snapshot) -> str:
    content = encode_snapshot(snapshot)
    name = snapshot_name(content, snapshot.created_at)
    store.write(name, content)
    for outdated in sorted(store.names())[:-SNAPSHOTS_KEPT]:
        store.delete(outdated)
    return name


def create_store(settings: Settings) -> SnapshotStore:
    if settings.index_github_repo:
        return GitHubReleaseStore(settings.index_github_repo, settings.index_github_token.get_secret_value())
    return DirectoryStore(settings.index_dir)


class DirectoryStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def names(self) -> list[str]:
        return [path.name for path in self._directory.glob("snapshot-*.zip")]

    def read(self, name: str) -> bytes:
        return (self._directory / name).read_bytes()

    def write(self, name: str, content: bytes) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        partial = self._directory / f"{name}.partial"
        partial.write_bytes(content)
        partial.replace(self._directory / name)

    def delete(self, name: str) -> None:
        (self._directory / name).unlink(missing_ok=True)


class GitHubReleaseStore:
    """Keeps snapshots as assets of one GitHub release, which costs nothing and needs no extra account."""

    def __init__(self, repo: str, token: str, transport: httpx.BaseTransport | None = None) -> None:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._repo_url = f"{GITHUB_API}/repos/{repo}"
        self._uploads_url = f"{GITHUB_UPLOADS}/repos/{repo}"
        self._client = httpx.Client(
            headers=headers, timeout=TRANSFER_TIMEOUT_SECONDS, follow_redirects=True, transport=transport
        )

    def names(self) -> list[str]:
        return list(self._asset_ids())

    def read(self, name: str) -> bytes:
        response = self._client.get(
            f"{self._repo_url}/releases/assets/{self._asset_ids()[name]}",
            headers={"Accept": "application/octet-stream"},
        )
        return response.raise_for_status().content

    def write(self, name: str, content: bytes) -> None:
        release = self._release() or self._create_release()
        self._client.post(
            f"{self._uploads_url}/releases/{release['id']}/assets",
            params={"name": name},
            content=content,
            headers={"Content-Type": "application/zip"},
        ).raise_for_status()

    def delete(self, name: str) -> None:
        self._client.delete(f"{self._repo_url}/releases/assets/{self._asset_ids()[name]}").raise_for_status()

    def _asset_ids(self) -> dict[str, int]:
        release = self._release()
        assets = release["assets"] if release else []
        return {
            asset["name"]: asset["id"]
            for asset in assets
            if asset["state"] == "uploaded" and asset["name"].startswith("snapshot-")
        }

    def _release(self) -> dict[str, Any] | None:
        response = self._client.get(f"{self._repo_url}/releases/tags/{RELEASE_TAG}")
        if response.status_code == httpx.codes.NOT_FOUND:
            return None
        release: dict[str, Any] = response.raise_for_status().json()
        return release

    def _create_release(self) -> dict[str, Any]:
        response = self._client.post(
            f"{self._repo_url}/releases",
            json={
                "tag_name": RELEASE_TAG,
                "name": "Search index",
                "body": "Snapshots written by the index workflow. Do not edit.",
                "prerelease": True,
            },
        )
        release: dict[str, Any] = response.raise_for_status().json()
        return release
