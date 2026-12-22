"""Real queries against the real model. The second column of golden.tsv is what the first hit must contain."""

import re
from pathlib import Path

import pytest

from chayan_semantic.config import Settings
from chayan_semantic.modules.documents import Kind
from chayan_semantic.modules.engine import SearchEngine, SearchRequest
from chayan_semantic.services.embedder import E5Embedder
from tests.support import NOW, document, snapshot_of

FIXTURES = Path(__file__).parents[1] / "fixtures"
MIN_FIRST_HIT_ACCURACY = 0.9
MIN_TOP_THREE_ACCURACY = 0.97

pytestmark = pytest.mark.model


def rows(name: str) -> list[list[str]]:
    return [line.split("\t") for line in (FIXTURES / name).read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def engine() -> SearchEngine:
    embedder = E5Embedder(Settings(_env_file=None).model_dir)
    documents = [
        document(str(i), title, Kind(kind), secondary=secondary, body=body)
        for i, (kind, title, secondary, body) in enumerate(rows("corpus.tsv"))
    ]
    return SearchEngine(snapshot_of(documents, embedder), embedder)


def titles(engine: SearchEngine, query: str) -> list[str]:
    return [hit.document.title for hit in engine.search(SearchRequest(query), now=NOW).hits]


def test_real_queries_find_the_expected_content(engine: SearchEngine) -> None:
    results = [(query, expected, titles(engine, query)) for query, expected in rows("golden.tsv")]
    first = [bool(found and re.search(expected, found[0])) for _, expected, found in results]
    top_three = [any(re.search(expected, title) for title in found[:3]) for _, expected, found in results]
    misses = "\n".join(
        f"{query!r} wanted {expected!r}, got {found[:3]}"
        for (query, expected, found), is_right in zip(results, first, strict=True)
        if not is_right
    )
    print(f"first hit {sum(first)}/{len(first)}, top three {sum(top_three)}/{len(top_three)}\n{misses}")
    assert sum(first) / len(first) >= MIN_FIRST_HIT_ACCURACY, misses
    assert sum(top_three) / len(top_three) >= MIN_TOP_THREE_ACCURACY, misses


@pytest.mark.parametrize("query", ["zzqqxxw", "asdkjh qwe"])
def test_gibberish_finds_nothing(engine: SearchEngine, query: str) -> None:
    assert titles(engine, query) == []
