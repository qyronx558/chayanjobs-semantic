"""Everything a replica needs to serve: documents and their vectors."""

import hashlib
from dataclasses import dataclass
from datetime import datetime

from chayan_semantic.modules.documents import Document
from chayan_semantic.modules.embedding import Vectors


class SnapshotError(Exception):
    pass


@dataclass(frozen=True)
class Snapshot:
    documents: list[Document]
    vectors: Vectors
    model_id: str
    created_at: datetime

    def __post_init__(self) -> None:
        if len(self.documents) != len(self.vectors):
            raise SnapshotError(f"{len(self.documents)} documents but {len(self.vectors)} vectors")

    def content_hash(self) -> str:
        digest = hashlib.sha256(self.model_id.encode())
        for document in self.documents:
            digest.update(document.to_json().encode())
        return digest.hexdigest()
