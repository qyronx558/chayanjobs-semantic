"""Builders and stand-ins shared by all tests."""

import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from itertools import count

import httpx
import numpy as np

from chayan_semantic.modules.documents import Document, Kind
from chayan_semantic.modules.embedding import Vectors
from chayan_semantic.modules.engine import SearchEngine
from chayan_semantic.modules.snapshot import Snapshot
from chayan_semantic.modules.text import tokenize

NOW = datetime(2026, 12, 20, tzinfo=UTC)
DIMENSIONS = 256


class WordEmbedder:
    """Texts that share words get similar vectors. Counts what it embeds."""

    model_id = "word-embedder"

    def __init__(self) -> None:
        self.embedded: list[str] = []

    def embed_passages(self, texts: Sequence[str]) -> Vectors:
        self.embedded += texts
        return np.stack([self.embed_query(text) for text in texts])

    def embed_query(self, query: str) -> Vectors:
        vector = np.full(DIMENSIONS, 0.01, dtype=np.float32)
        for word in tokenize(query):
            vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1
        return vector / np.linalg.norm(vector)


def document(id: str, title: str, kind: Kind = Kind.JOB, **fields: object) -> Document:
    defaults = {"url": f"/{kind}/{id}", "created_at": NOW - timedelta(days=1)}
    return Document(kind=kind, id=id, title=title, **{**defaults, **fields})


def snapshot_of(documents: Sequence[Document], embedder: WordEmbedder) -> Snapshot:
    vectors = embedder.embed_passages([d.embedding_text() for d in documents])
    return Snapshot(list(documents), vectors, embedder.model_id, NOW)


def engine_of(*documents: Document) -> SearchEngine:
    embedder = WordEmbedder()
    return SearchEngine(snapshot_of(documents, embedder), embedder)


class FakeGitHub:
    def __init__(self) -> None:
        self.assets: dict[int, tuple[str, bytes]] = {}
        self.has_release = False
        self._new_ids = count(1)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path.endswith("/assets"):
            self.assets[next(self._new_ids)] = (request.url.params["name"], request.content)
            return httpx.Response(201, json={})
        if request.method == "POST":
            self.has_release = True
            return httpx.Response(201, json=self._release())
        if "/releases/assets/" in path:
            asset_id = int(path.rsplit("/", 1)[-1])
            if request.method == "DELETE":
                del self.assets[asset_id]
                return httpx.Response(204)
            return httpx.Response(200, content=self.assets[asset_id][1])
        return httpx.Response(200, json=self._release()) if self.has_release else httpx.Response(404)

    def _release(self) -> dict[str, object]:
        assets = [{"id": i, "name": name, "state": "uploaded"} for i, (name, _) in self.assets.items()]
        return {"id": 1, "assets": assets}


class MemoryStore:
    """A snapshot store without files."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def names(self) -> list[str]:
        return list(self.files)

    def read(self, name: str) -> bytes:
        return self.files[name]

    def write(self, name: str, content: bytes) -> None:
        self.files[name] = content

    def delete(self, name: str) -> None:
        del self.files[name]


def fillers(number: int = 12) -> list[Document]:
    """Unrelated documents, so that a match has something to stand out from."""
    return [document(f"filler{i}", f"Filler{i} notice{i} words{i}", Kind.BLOG) for i in range(number)]
