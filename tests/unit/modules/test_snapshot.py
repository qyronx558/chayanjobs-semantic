from dataclasses import replace
from datetime import timedelta

import pytest

from chayan_semantic.modules.snapshot import Snapshot, SnapshotError
from tests.support import NOW, WordEmbedder, document, snapshot_of

SNAPSHOT = snapshot_of([document("a", "Railway"), document("b", "Bank")], WordEmbedder())


def test_every_document_needs_a_vector() -> None:
    with pytest.raises(SnapshotError, match="2 documents but 1 vectors"):
        Snapshot(SNAPSHOT.documents, SNAPSHOT.vectors[:1], "model", NOW)


def test_the_content_hash_ignores_when_the_snapshot_was_made() -> None:
    assert replace(SNAPSHOT, created_at=NOW + timedelta(days=1)).content_hash() == SNAPSHOT.content_hash()


def test_the_content_hash_notices_every_other_change() -> None:
    moved = [replace(SNAPSHOT.documents[0], url="/moved"), SNAPSHOT.documents[1]]
    assert replace(SNAPSHOT, documents=moved).content_hash() != SNAPSHOT.content_hash()
    assert replace(SNAPSHOT, model_id="other").content_hash() != SNAPSHOT.content_hash()
