from chayan_semantic.modules.documents import Kind
from chayan_semantic.modules.duplicates import find_duplicates
from tests.support import WordEmbedder, document, fillers, snapshot_of


def test_pages_of_the_same_kind_with_the_same_text_are_paired_once(embedder: WordEmbedder) -> None:
    documents = [
        document("a", "Railway Technician Notice"),
        document("b", "Railway Technician Notice"),
        document("c", "Railway Technician Notice", Kind.RESULT),
        *fillers(),
    ]
    (pair,) = find_duplicates(snapshot_of(documents, embedder), min_similarity=0.97)
    assert (pair.first.id, pair.second.id) == ("a", "b")


def test_the_most_similar_pair_comes_first(embedder: WordEmbedder) -> None:
    documents = [
        document("a", "one two three four"),
        document("b", "one two three five"),
        document("c", "one two three four"),
    ]
    pairs = find_duplicates(snapshot_of(documents, embedder), min_similarity=0.7)
    assert (pairs[0].first.id, pairs[0].second.id) == ("a", "c")
    assert len(pairs) == 3
