"""The file format of a snapshot: one immutable zip whose name carries its creation time and checksum."""

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime

import numpy as np

from chayan_semantic.modules.documents import Document
from chayan_semantic.modules.snapshot import Snapshot, SnapshotError

FORMAT_VERSION = 1


def encode_snapshot(snapshot: Snapshot) -> bytes:
    manifest = {
        "format": FORMAT_VERSION,
        "model_id": snapshot.model_id,
        "created_at": snapshot.created_at.isoformat(),
        "documents": len(snapshot.documents),
    }
    vector_file = io.BytesIO()
    np.save(vector_file, snapshot.vectors.astype(np.float16), allow_pickle=False)
    archive_file = io.BytesIO()
    with zipfile.ZipFile(archive_file, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("documents.jsonl", "\n".join(d.to_json() for d in snapshot.documents))
        archive.writestr("vectors.npy", vector_file.getvalue())
    return archive_file.getvalue()


def decode_snapshot(content: bytes) -> Snapshot:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            if manifest["format"] != FORMAT_VERSION:
                raise SnapshotError(f"Unsupported snapshot format {manifest['format']}")
            lines = archive.read("documents.jsonl").decode().split("\n")
            vectors = np.load(io.BytesIO(archive.read("vectors.npy")), allow_pickle=False)
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise SnapshotError(f"Snapshot is damaged: {error}") from error
    return Snapshot(
        documents=[Document.from_json(line) for line in lines if line],
        vectors=vectors.astype(np.float32),
        model_id=manifest["model_id"],
        created_at=datetime.fromisoformat(manifest["created_at"]),
    )


def snapshot_name(content: bytes, created_at: datetime) -> str:
    stamp = created_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"snapshot-{stamp}-{hashlib.sha256(content).hexdigest()[:16]}.zip"


def verify_checksum(name: str, content: bytes) -> None:
    expected = name.removesuffix(".zip").rsplit("-", 1)[-1]
    if not hashlib.sha256(content).hexdigest().startswith(expected):
        raise SnapshotError(f"Checksum of {name} does not match its content")
