"""Rules that must hold for any input. Hypothesis looks for one that breaks them."""

import string
from datetime import timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from chayan_semantic.modules.documents import Document, Kind
from chayan_semantic.modules.engine import SearchRequest, Sort
from chayan_semantic.modules.text import query_terms, tokenize
from chayan_semantic.services.database import plain_text
from chayan_semantic.services.snapshot_file import decode_snapshot, encode_snapshot
from tests.support import NOW, WordEmbedder, engine_of, snapshot_of

DEVANAGARI = "".join(map(chr, range(0x0900, 0x0980)))
TEXTS = st.text(max_size=40) | st.text(
    alphabet=DEVANAGARI + string.ascii_letters + " 0123456789", max_size=40
)
MOMENTS = st.none() | st.integers(-1000, 1000).map(lambda hours: NOW + timedelta(hours=hours))
DOCUMENTS = st.lists(
    st.builds(
        Document,
        kind=st.sampled_from(Kind),
        id=st.text(string.ascii_lowercase, min_size=1, max_size=8),
        title=TEXTS,
        url=st.just("/"),
        secondary=TEXTS,
        body=TEXTS,
        created_at=MOMENTS,
        closes_at=MOMENTS,
    ),
    min_size=1,
    max_size=8,
    unique_by=lambda document: document.key,
)


@given(TEXTS)
def test_terms_are_never_empty_or_spaced(text: str) -> None:
    assert all(term and term == term.strip() and " " not in term for term in tokenize(text))
    assert set(query_terms(text)) <= set(tokenize(text))


@given(DOCUMENTS)
def test_any_document_survives_the_snapshot_file(documents: list[Document]) -> None:
    snapshot = snapshot_of(documents, WordEmbedder())
    assert decode_snapshot(encode_snapshot(snapshot)).documents == documents


@given(DOCUMENTS, TEXTS, st.sampled_from(Sort), st.booleans())
def test_any_search_gives_a_consistent_answer(
    documents: list[Document], query: str, sort: Sort, open_only: bool
) -> None:
    result = engine_of(*documents).search(SearchRequest(query, sort=sort, open_only=open_only), now=NOW)
    scores = [hit.score for hit in result.hits]
    assert result.total == len(scores) == sum(result.facets.values()) <= len(documents)
    assert len({hit.document.key for hit in result.hits}) == len(scores)
    if sort is Sort.RELEVANCE:
        assert scores == sorted(scores, reverse=True)


@given(DOCUMENTS, st.integers(1, 5))
def test_pages_put_together_are_the_whole_answer(documents: list[Document], size: int) -> None:
    engine = engine_of(*documents)
    query = documents[0].title
    whole = engine.search(SearchRequest(query, limit=100), now=NOW).hits
    pages = [
        engine.search(SearchRequest(query, offset=offset, limit=size), now=NOW).hits
        for offset in range(0, len(documents), size)
    ]
    assert [hit for page in pages for hit in page] == whole


@given(st.text(max_size=100))
def test_plain_text_has_no_stray_spaces(markup: str) -> None:
    text = plain_text(markup)
    assert text == " ".join(text.split())


@pytest.mark.parametrize("sign", ["ॐ", "ऽ"])
def test_a_post_with_a_hindu_sign_can_be_indexed(sign: str) -> None:
    documents = [Document(Kind.BLOG, "a", f"{sign} Railway", "/")]
    assert engine_of(*documents).search(SearchRequest("railway"), now=NOW).total == 1
