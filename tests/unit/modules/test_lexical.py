import numpy as np
import pytest

from chayan_semantic.modules.documents import Document
from chayan_semantic.modules.lexical import LexicalIndex
from tests.support import document, fillers


def best_first(query: str, *documents: Document) -> list[str]:
    scores = LexicalIndex([*documents, *fillers()]).match(query).scores
    matching = [i for i in np.argsort(-scores, kind="stable") if scores[i] > 0]
    return [[*documents, *fillers()][i].id for i in matching]


def test_a_title_counts_more_than_details_and_details_more_than_the_body() -> None:
    documents = (
        document("body", "One", body="surveyor"),
        document("secondary", "Two", secondary="surveyor"),
        document("title", "Surveyor"),
    )
    assert best_first("surveyor", *documents) == ["title", "secondary", "body"]


def test_a_rare_word_counts_more_than_a_common_one() -> None:
    common = [document(f"common{i}", f"Officer branch{i}") for i in range(8)]
    assert best_first("officer surveyor", document("rare", "Surveyor"), *common)[0] == "rare"


def test_the_same_word_in_a_shorter_text_counts_more() -> None:
    long = document("long", "Surveyor", body="many other words that dilute the only one that matters")
    assert best_first("surveyor", long, document("short", "Surveyor")) == ["short", "long"]


def test_coverage_is_the_share_of_query_words_found() -> None:
    documents = [document("both", "Junior Surveyor"), document("one", "Surveyor"), document("none", "Cook")]
    assert LexicalIndex(documents).match("junior surveyor").coverage.tolist() == [1.0, 0.5, 0.0]


@pytest.mark.parametrize("typed", ["survyor", "surveyer", "survey"])
def test_typos_and_unfinished_words_are_found(typed: str) -> None:
    assert best_first(typed, document("a", "Surveyor")) == ["a"]


@pytest.mark.parametrize("typed", ["s", "coo", "2025", "xyz"])
def test_short_words_and_numbers_are_not_corrected(typed: str) -> None:
    assert best_first(typed, document("a", "Cock Surveyor 2026")) == []


def test_only_the_last_known_word_may_be_unfinished() -> None:
    documents = (document("exact", "Cook"), document("longer", "Cookery"))
    assert best_first("cook", *documents) == ["exact", "longer"]
    assert best_first("cook surveyor", *documents) == ["exact"]


def test_an_exam_body_is_found_by_what_it_recruits_for() -> None:
    assert best_first("railway", document("a", "RRB Group D")) == ["a"]


def test_the_kind_of_a_document_is_searchable() -> None:
    assert best_first("private", document("a", "Cook", kind="private_job")) == ["a"]


def test_an_empty_index_matches_nothing() -> None:
    assert LexicalIndex([]).match("railway").scores.tolist() == []


def test_missing_half_of_the_words_leaves_a_quarter_of_the_score() -> None:
    index = LexicalIndex([document("a", "Surveyor"), *fillers()])
    whole, half = index.match("surveyor").scores[0], index.match("surveyor qqqqq").scores[0]
    assert half == pytest.approx(whole / 4)
