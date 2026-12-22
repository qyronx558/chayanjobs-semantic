import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from chayan_semantic.config import Settings
from tests.postgres import Website, private_server, programs
from tests.support import MemoryStore, WordEmbedder

MODEL_DIR = Path(__file__).parents[1] / "models"


@pytest.fixture
def embedder() -> WordEmbedder:
    return WordEmbedder()


@pytest.fixture
def memory_store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, api_keys="first, second", allow_anonymous=False)


@pytest.fixture(scope="session")
def model_dir() -> Path:
    return MODEL_DIR


@pytest.fixture(scope="session")
def database_server() -> Iterator[str]:
    """TEST_DATABASE_URL when set, otherwise a throwaway server that only lives as long as the tests."""
    configured = os.environ.get("TEST_DATABASE_URL")
    if configured:
        yield configured
        return
    binaries = programs()
    if binaries is None:
        pytest.skip("Needs PostgreSQL: install it or set TEST_DATABASE_URL")
    with private_server(binaries) as url:
        yield url


@pytest.fixture
def website(database_server: str) -> Iterator[Website]:
    website = Website(database_server)
    yield website
    website.drop()
