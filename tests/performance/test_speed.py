"""Guards against a search becoming many times slower. The budgets are far above the normal times."""

from time import perf_counter

import numpy as np
import pytest

from chayan_semantic.modules.documents import Kind
from chayan_semantic.modules.engine import SearchEngine, SearchRequest
from chayan_semantic.modules.snapshot import Snapshot
from tests.support import DIMENSIONS, NOW, WordEmbedder, document

DOCUMENT_COUNT = 10_000
WORDS = [f"{a}{b}{c}" for a in "bdgklmnprst" for b in "aeiou" for c in ("nak", "rit", "lom", "sud")]
QUERIES = ["bannak", "bannka derrit", "bann", "gilom posud kanak", "railway bharti"] * 10
MEDIAN_BUDGET_SECONDS = 0.1
LOAD_BUDGET_SECONDS = 30


@pytest.fixture(scope="module")
def snapshot() -> Snapshot:
    random = np.random.default_rng(1)
    kinds = list(Kind)
    documents = [
        document(str(i), " ".join(random.choice(WORDS, 6)), kinds[i % len(kinds)], body=" ".join(body))
        for i, body in enumerate(random.choice(WORDS, (DOCUMENT_COUNT, 40)))
    ]
    vectors = random.normal(size=(DOCUMENT_COUNT, DIMENSIONS)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return Snapshot(documents, vectors, WordEmbedder.model_id, NOW)


def test_loading_and_searching_stay_within_budget(snapshot: Snapshot) -> None:
    started = perf_counter()
    engine = SearchEngine(snapshot, WordEmbedder())
    load_seconds = perf_counter() - started
    durations = []
    for query in QUERIES:
        started = perf_counter()
        engine.search(SearchRequest(query), now=NOW)
        durations.append(perf_counter() - started)
    print(f"load {load_seconds:.2f} s, median search {np.median(durations) * 1000:.1f} ms")
    assert load_seconds < LOAD_BUDGET_SECONDS
    assert np.median(durations) < MEDIAN_BUDGET_SECONDS
