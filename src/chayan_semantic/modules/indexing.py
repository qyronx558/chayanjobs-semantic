"""Builds the next snapshot, embedding only the documents whose text changed."""

import logging
from collections.abc import Sequence
from datetime import datetime

import numpy as np

from chayan_semantic.modules.documents import Document
from chayan_semantic.modules.embedding import Embedder, Vectors
from chayan_semantic.modules.snapshot import Snapshot

logger = logging.getLogger(__name__)


class EmptySourceError(Exception):
    pass


def build_snapshot(
    documents: Sequence[Document], previous: Snapshot | None, embedder: Embedder, read_at: datetime
) -> Snapshot:
    if not documents:
        raise EmptySourceError("The database returned no public content, so the current index was kept")
    reusable = previous if previous and previous.model_id == embedder.model_id else None
    return Snapshot(
        documents=list(documents),
        vectors=_embed_changed(documents, reusable, embedder),
        model_id=embedder.model_id,
        created_at=read_at,
    )


def _embed_changed(documents: Sequence[Document], previous: Snapshot | None, embedder: Embedder) -> Vectors:
    known: dict[str, Vectors] = {}
    if previous:
        hashes = (document.embedding_hash() for document in previous.documents)
        known = dict(zip(hashes, previous.vectors, strict=True))
    changed = {d.embedding_hash(): d.embedding_text() for d in documents if d.embedding_hash() not in known}
    logger.info("Embedding %d of %d documents", len(changed), len(documents))
    if changed:
        known.update(zip(changed, embedder.embed_passages(list(changed.values())), strict=True))
    return np.stack([known[document.embedding_hash()] for document in documents])
