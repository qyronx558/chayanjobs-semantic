import io
import json
import zipfile
from datetime import timedelta, timezone

import numpy as np
import pytest

from chayan_semantic.modules.snapshot import SnapshotError
from chayan_semantic.services.snapshot_file import (
    decode_snapshot,
    encode_snapshot,
    snapshot_name,
    verify_checksum,
)
from tests.support import NOW, WordEmbedder, document, snapshot_of

DOCUMENTS = [document("a", "Railway", closes_at=NOW), document("b", "बैंक")]


def test_a_snapshot_survives_being_saved(embedder: WordEmbedder) -> None:
    snapshot = snapshot_of(DOCUMENTS, embedder)
    loaded = decode_snapshot(encode_snapshot(snapshot))
    assert loaded.documents == snapshot.documents
    assert loaded.vectors == pytest.approx(snapshot.vectors, abs=1e-3)


def rewritten(content: bytes, name: str, replacement: bytes | None) -> bytes:
    """The same archive with one member replaced, or left out when there is no replacement."""
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(output, "w") as target:
        for member in source.namelist():
            body = replacement if member == name else source.read(member)
            if body is not None:
                target.writestr(member, body)
    return output.getvalue()


@pytest.mark.parametrize("member", ["manifest.json", "documents.jsonl", "vectors.npy"])
def test_a_file_with_a_missing_part_is_refused(member: str, embedder: WordEmbedder) -> None:
    content = encode_snapshot(snapshot_of(DOCUMENTS, embedder))
    with pytest.raises(SnapshotError, match="damaged"):
        decode_snapshot(rewritten(content, member, None))


def test_a_file_that_is_no_archive_is_refused() -> None:
    with pytest.raises(SnapshotError, match="damaged"):
        decode_snapshot(b"not a zip")


def test_a_newer_file_format_is_refused(embedder: WordEmbedder) -> None:
    content = encode_snapshot(snapshot_of(DOCUMENTS, embedder))
    with pytest.raises(SnapshotError, match="Unsupported snapshot format 99"):
        decode_snapshot(rewritten(content, "manifest.json", json.dumps({"format": 99}).encode()))


def test_vectors_with_embedded_python_objects_are_refused(embedder: WordEmbedder) -> None:
    unsafe = io.BytesIO()
    np.save(unsafe, np.array([{"any": "object"}], dtype=object), allow_pickle=True)
    content = encode_snapshot(snapshot_of(DOCUMENTS, embedder))
    with pytest.raises(SnapshotError):
        decode_snapshot(rewritten(content, "vectors.npy", unsafe.getvalue()))


def test_names_sort_by_creation_time_whatever_the_time_zone() -> None:
    india = timezone(timedelta(hours=5, minutes=30))
    earlier = snapshot_name(b"z", NOW.astimezone(india))
    later = snapshot_name(b"a", NOW + timedelta(seconds=1))
    assert earlier.startswith("snapshot-20261220T000000Z-")
    assert earlier < later


def test_the_checksum_in_the_name_must_match() -> None:
    name = snapshot_name(b"content", NOW)
    verify_checksum(name, b"content")
    with pytest.raises(SnapshotError, match="Checksum"):
        verify_checksum(name, b"Content")
