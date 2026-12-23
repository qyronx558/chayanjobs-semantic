from pathlib import Path

import pytest

from chayan_semantic import cli
from chayan_semantic.config import Settings
from chayan_semantic.services import index_service
from chayan_semantic.services.snapshot_store import DirectoryStore
from tests.support import WordEmbedder, document, fillers


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Runs one command against an index in a temporary folder and returns the servers it started."""
    settings = Settings(
        _env_file=None, source_database_url="postgresql://db", index_dir=tmp_path, api_keys="key"
    )
    servers: list[tuple[str, int]] = []
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "E5Embedder", lambda model_dir: WordEmbedder())
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, host, port: servers.append((host, port)))
    monkeypatch.setattr(
        index_service, "read_documents", lambda *_: [document("a", "Railway रेलवे"), *fillers()]
    )

    def run(*arguments: str) -> list[tuple[str, int]]:
        monkeypatch.setattr("sys.argv", ["chayan-semantic", *arguments])
        cli.main()
        return servers

    return run


def test_index_publishes_and_does_not_serve(run, tmp_path: Path) -> None:
    assert run("index") == []
    assert len(DirectoryStore(tmp_path).names()) == 1


def test_serve_answers_without_touching_the_index(run, tmp_path: Path) -> None:
    assert run("serve", "--host", "0.0.0.0", "--port", "9000") == [("0.0.0.0", 9000)]
    assert DirectoryStore(tmp_path).names() == []


def test_run_updates_the_index_and_then_serves_on_this_computer_only(run, tmp_path: Path) -> None:
    assert run("run") == [("127.0.0.1", 8100)]
    assert len(DirectoryStore(tmp_path).names()) == 1


def test_search_prints_the_results(run, capsys: pytest.CaptureFixture[str]) -> None:
    run("index")
    run("search", "railway", "रेलवे")
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "1 results"
    assert lines[1].endswith("job          Railway रेलवे")


def test_searching_without_an_index_says_what_to_do(run) -> None:
    with pytest.raises(SystemExit, match="Run `chayan-semantic index` first"):
        run("search", "railway")


def test_an_empty_database_stops_with_an_explanation(run, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(index_service, "read_documents", lambda *_: [])
    with pytest.raises(SystemExit, match="no public content"):
        run("index")


@pytest.mark.parametrize("arguments", [[], ["unknown"], ["search"], ["serve", "--port", "x"]])
def test_wrong_usage_is_refused(run, arguments: list[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        run(*arguments)
    assert stop.value.code == 2


def test_duplicates_lists_pages_with_the_same_text(run, monkeypatch, capsys) -> None:
    twins = [document("a", "Same railway notice"), document("b", "Same railway notice")]
    monkeypatch.setattr(index_service, "read_documents", lambda *_: [*twins, *fillers()])
    run("index")
    run("duplicates")
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "1 similar pairs"
    assert lines[1].endswith("/job/a  /job/b")


def test_duplicates_needs_an_index(run) -> None:
    with pytest.raises(SystemExit, match="There is no index yet"):
        run("duplicates")
