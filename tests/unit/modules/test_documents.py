import json
from dataclasses import replace
from datetime import timedelta

import pytest

from chayan_semantic.modules.documents import EMBEDDED_BODY_CHARS, Document, Kind
from tests.support import NOW, document

RAILWAY = document("a", "Railway", secondary="RRB", body="Apply now", closes_at=NOW)


def test_the_same_id_in_two_kinds_gives_two_keys() -> None:
    assert document("1", "NDA", Kind.JOB).key == "job:1"
    assert document("1", "NDA", Kind.RESULT).key == "result:1"


def test_a_document_closes_after_its_deadline_not_at_it() -> None:
    assert not RAILWAY.is_closed(NOW)
    assert RAILWAY.is_closed(NOW + timedelta(seconds=1))
    assert not document("b", "Undated").is_closed(NOW)


def test_empty_fields_are_left_out_of_the_embedded_text() -> None:
    assert RAILWAY.embedding_text() == "Railway. RRB. Apply now"
    assert document("b", "Railway").embedding_text() == "Railway"


def test_only_changes_to_the_embedded_text_change_its_hash() -> None:
    long = replace(RAILWAY, body="x" * EMBEDDED_BODY_CHARS)
    assert long.embedding_hash() == replace(long, body=long.body + "tail", url="/moved").embedding_hash()
    assert long.embedding_hash() != replace(long, title="Bank").embedding_hash()


def test_a_document_survives_json_with_and_without_dates() -> None:
    for original in (RAILWAY, replace(RAILWAY, title="रेलवे\nभर्ती", created_at=None, closes_at=None)):
        assert Document.from_json(original.to_json()) == original
        assert "\n" not in original.to_json()


def test_an_unknown_kind_is_refused() -> None:
    fields = json.loads(RAILWAY.to_json())
    with pytest.raises(ValueError, match="podcast"):
        Document.from_json(json.dumps({**fields, "kind": "podcast"}))


def test_a_value_that_is_no_date_cannot_be_saved() -> None:
    with pytest.raises(TypeError, match="set"):
        replace(RAILWAY, body={"a"}).to_json()  # type: ignore[arg-type]
