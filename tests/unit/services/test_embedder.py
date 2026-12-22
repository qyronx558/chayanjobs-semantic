from pathlib import Path

import pytest

from chayan_semantic.services import embedder
from chayan_semantic.services.embedder import MODEL_FILE, MODEL_REVISION, TOKENIZER_FILE, download_model


@pytest.fixture
def downloads(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(embedder, "snapshot_download", lambda repo, **options: calls.append(options))
    return calls


def test_a_missing_model_is_downloaded_at_the_pinned_revision(
    tmp_path: Path, downloads: list[dict[str, object]]
) -> None:
    assert download_model(tmp_path) == tmp_path
    assert downloads[0]["revision"] == MODEL_REVISION
    assert downloads[0]["allow_patterns"] == [MODEL_FILE, TOKENIZER_FILE]


def test_a_complete_model_is_not_downloaded_again(tmp_path: Path, downloads: list[dict[str, object]]) -> None:
    for name in (MODEL_FILE, TOKENIZER_FILE):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).touch()
    download_model(tmp_path)
    assert downloads == []


def test_a_partly_downloaded_model_is_completed(tmp_path: Path, downloads: list[dict[str, object]]) -> None:
    (tmp_path / TOKENIZER_FILE).touch()
    download_model(tmp_path)
    assert len(downloads) == 1
