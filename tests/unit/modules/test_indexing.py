import numpy as np
import pytest

from chayan_semantic.modules.indexing import EmptySourceError, build_snapshot
from tests.support import NOW, WordEmbedder, document

DOCUMENTS = [document("a", "Railway"), document("b", "Bank")]


def test_vectors_stay_with_their_documents(embedder: WordEmbedder) -> None:
    previous = build_snapshot(DOCUMENTS, None, embedder, NOW)
    reordered = [DOCUMENTS[1], document("c", "Police"), DOCUMENTS[0]]
    snapshot = build_snapshot(reordered, previous, embedder, NOW)
    for vector, title in zip(snapshot.vectors, ("Bank", "Police", "Railway"), strict=True):
        assert np.array_equal(vector, embedder.embed_query(title))


def test_equal_texts_are_embedded_once(embedder: WordEmbedder) -> None:
    snapshot = build_snapshot([document("a", "NDA"), document("b", "NDA")], None, embedder, NOW)
    assert embedder.embedded == ["NDA"]
    assert len(snapshot.vectors) == 2


def test_vectors_of_another_model_are_never_reused(embedder: WordEmbedder) -> None:
    previous = build_snapshot(DOCUMENTS, None, embedder, NOW)
    other = WordEmbedder()
    other.model_id = "other"
    build_snapshot(DOCUMENTS, previous, other, NOW)
    assert sorted(other.embedded) == ["Bank", "Railway"]


def test_there_is_no_snapshot_of_nothing(embedder: WordEmbedder) -> None:
    with pytest.raises(EmptySourceError):
        build_snapshot([], None, embedder, NOW)
