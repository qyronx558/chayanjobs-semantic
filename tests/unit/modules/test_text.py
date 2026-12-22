import pytest

from chayan_semantic.modules.text import query_terms, romanize, tokenize


@pytest.mark.parametrize(
    ("typed", "same_as"),
    [
        ("रेलवे भर्ती", "railway recruitment"),
        ("bank naukri", "banking jobs"),
        ("10वीं पास", "10th pass"),
        ("dasvi pass", "10th pass"),
        ("doctors", "doctor"),
        ("work from home", "wfh"),
        ("hall ticket", "admit card"),
    ],
)
def test_different_spellings_become_the_same_terms(typed: str, same_as: str) -> None:
    assert tokenize(typed) == tokenize(same_as)


@pytest.mark.parametrize("word", ["syllabus", "status", "access", "analysis", "gas"])
def test_words_that_only_look_plural_are_kept(word: str) -> None:
    assert tokenize(word) == [word]


def test_common_words_are_ignored_unless_nothing_else_is_left() -> None:
    assert query_terms("latest jobs for nurse") == ["nurse"]
    assert query_terms("latest jobs") == ["latest", "job"]


def test_text_without_words_has_no_terms() -> None:
    assert query_terms("?!") == []


@pytest.mark.parametrize("sign", ["ॐ", "ऽ", "्", "ॐ ॐ"])
def test_signs_without_a_latin_spelling_are_no_terms(sign: str) -> None:
    assert tokenize(sign) == []
    assert tokenize(f"{sign} railway") == ["railway"]


@pytest.mark.parametrize(
    ("word", "latin"), [("बैंक", "baink"), ("सरकारी", "sarakari"), ("परीक्षा", "pariksha"), ("ऊँट", "unt")]
)
def test_hindi_is_spelled_the_way_people_type_it(word: str, latin: str) -> None:
    assert romanize(word) == latin


def test_numbers_are_kept_in_either_script() -> None:
    assert tokenize("२०२६ 2026") == ["2026", "2026"]
    assert tokenize("Group4") == ["group", "4"]


@pytest.mark.parametrize("text", ["12th", "12 th", "12वीं", "१२वीं", "barahvi"])
def test_class_levels_have_one_spelling(text: str) -> None:
    assert tokenize(text) == ["12th"]


def test_repeated_query_words_count_once() -> None:
    assert query_terms("nurse nurse nursing") == ["nurse"]


@pytest.mark.xfail(strict=True, reason="Known gap: phrases are also replaced inside longer words")
@pytest.mark.parametrize(
    ("typed", "same_as"), [("sub inspectors", "sub inspector"), ("post officer", "officer post")]
)
def test_phrases_only_match_whole_words(typed: str, same_as: str) -> None:
    assert sorted(tokenize(typed)) == sorted(tokenize(same_as))
