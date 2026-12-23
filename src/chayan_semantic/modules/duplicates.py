"""Finds pages that say nearly the same thing, which search engines treat as low value."""

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from chayan_semantic.modules.documents import Document
from chayan_semantic.modules.snapshot import Snapshot

BLOCK_SIZE = 512


@dataclass(frozen=True)
class DuplicatePair:
    first: Document
    second: Document
    similarity: float


def find_duplicates(snapshot: Snapshot, min_similarity: float) -> list[DuplicatePair]:
    """Pairs of the same kind, most similar first."""
    pairs = (pair for pair in _similar_pairs(snapshot, min_similarity) if pair.first.kind == pair.second.kind)
    return sorted(pairs, key=lambda pair: -pair.similarity)


def _similar_pairs(snapshot: Snapshot, min_similarity: float) -> Iterator[DuplicatePair]:
    documents, vectors = snapshot.documents, snapshot.vectors
    for start in range(0, len(documents), BLOCK_SIZE):
        similarities = vectors[start : start + BLOCK_SIZE] @ vectors.T
        for row, second in np.argwhere(similarities >= min_similarity):
            first = start + int(row)
            if first < second:
                yield DuplicatePair(documents[first], documents[second], float(similarities[row, second]))
