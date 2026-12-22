"""The real language model."""

from pathlib import Path

import numpy as np
import pytest

from chayan_semantic.services.embedder import BATCH_SIZE, E5Embedder

pytestmark = pytest.mark.model


@pytest.fixture(scope="module")
def embedder(model_dir: Path) -> E5Embedder:
    return E5Embedder(model_dir)


def test_vectors_have_unit_length(embedder: E5Embedder) -> None:
    vectors = embedder.embed_passages(["Railway recruitment", "रेलवे भर्ती", "x" * 5000])
    assert np.linalg.norm(vectors, axis=1) == pytest.approx(1, abs=1e-5)


def test_batches_return_vectors_in_the_order_of_the_texts(embedder: E5Embedder) -> None:
    texts = [f"{'railway ' * (i % 5 + 1)}post {i}" for i in range(BATCH_SIZE + 3)]
    together = embedder.embed_passages(texts)
    alone = np.concatenate([embedder.embed_passages([text]) for text in texts])
    assert (together @ alone.T).argmax(axis=1).tolist() == list(range(len(texts)))


def test_the_same_meaning_in_two_languages_is_closer_than_another_topic(embedder: E5Embedder) -> None:
    passages = embedder.embed_passages(["रेलवे भर्ती 2026", "Chocolate cake recipe"])
    same, other = passages @ embedder.embed_query("railway recruitment")
    assert same > other


def test_no_texts_give_no_vectors(embedder: E5Embedder) -> None:
    assert len(embedder.embed_passages([])) == 0
