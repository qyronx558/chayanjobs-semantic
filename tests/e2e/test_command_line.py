"""The installed program as a user runs it: real processes, database, model and HTTP."""

import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest

from tests.postgres import Website

pytestmark = pytest.mark.model

PROGRAM = [sys.executable, "-c", "from chayan_semantic.cli import main; main()"]
START_TIMEOUT_SECONDS = 60
KEY = {"Authorization": "Bearer secret"}


@pytest.fixture
def environment(website: Website, tmp_path: Path, model_dir: Path) -> dict[str, str]:
    website.add("Job", "railway", title="Railway Technician Recruitment 2026")
    website.add("Job", "bank", title="Bank Clerk Recruitment 2026")
    website.add("BlogPost", "resume", title="How to write a resume")
    return {
        **os.environ,
        "SOURCE_DATABASE_URL": website.url,
        "INDEX_DIR": str(tmp_path / "index"),
        "INDEX_GITHUB_REPO": "",
        "INDEX_REFRESH_SECONDS": "0.2",
        "MODEL_DIR": str(model_dir),
        "API_KEYS": "secret",
        "ALLOW_ANONYMOUS": "false",
        "PYTHONIOENCODING": "utf-8",
    }


def execute(environment: dict[str, str], folder: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*PROGRAM, *arguments],
        env=environment,
        cwd=folder,
        capture_output=True,
        encoding="utf-8",
        timeout=START_TIMEOUT_SECONDS,
    )


def eventually(is_true: Callable[[], bool]) -> None:
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            if is_true():
                return
        except httpx.TransportError:
            pass
        time.sleep(0.1)
    pytest.fail("Timed out")


@pytest.fixture
def server(environment: dict[str, str], tmp_path: Path) -> Iterator[httpx.Client]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = str(probe.getsockname()[1])
    with (tmp_path / "server.log").open("w") as log:
        process = subprocess.Popen(
            [*PROGRAM, "run", "--port", port], env=environment, cwd=tmp_path, stdout=log, stderr=log
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
                eventually(lambda: client.get("/healthz").status_code == 200)
                yield client
        finally:
            process.terminate()
            process.wait(START_TIMEOUT_SECONDS)


def test_a_visitor_searches_and_a_new_post_appears_without_a_restart(
    server: httpx.Client, website: Website, environment: dict[str, str], tmp_path: Path
) -> None:
    assert server.get("/v1/search?q=railwy").status_code == 401
    hits = server.get("/v1/search", params={"q": "railwy bharti"}, headers=KEY).json()["hits"]
    assert hits[0]["url"] == "/apply/railway-slug"

    website.add("Job", "nurse", title="Staff Nurse Recruitment 2026")
    assert execute(environment, tmp_path, "index").returncode == 0
    eventually(lambda: server.get("/healthz").json()["documents"] == 4)
    hits = server.get("/v1/search", params={"q": "नर्स"}, headers=KEY).json()["hits"]
    assert hits[0]["id"] == "nurse"


def test_commands_in_the_terminal(environment: dict[str, str], tmp_path: Path) -> None:
    missing = execute(environment, tmp_path, "search", "bank")
    assert missing.returncode == 1
    assert missing.stderr.startswith("Error: There is no index yet")

    assert "Published snapshot-" in execute(environment, tmp_path, "index").stderr
    assert "already up to date" in execute(environment, tmp_path, "index").stderr
    assert "Bank Clerk" in execute(environment, tmp_path, "search", "bank").stdout.splitlines()[1]
