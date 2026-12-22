"""Many visitors search while a new index replaces the old one."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from chayan_semantic.services.index_service import update_index
from chayan_semantic.services.search_service import SearchAnswer, SearchRequest, SearchService
from tests.support import NOW, MemoryStore, WordEmbedder, document, fillers

VERSIONS = 6
SEARCHES = 400


def test_every_answer_comes_from_exactly_one_index(memory_store: MemoryStore, embedder: WordEmbedder) -> None:
    def publish(version: int) -> None:
        nurses = [document(f"v{version}-{i}", "Nurse") for i in range(version + 1)]
        update_index(memory_store, embedder, [*nurses, *fillers()], NOW + timedelta(hours=version))

    publish(0)
    service = SearchService(memory_store, embedder)
    service.refresh()

    def search(_: int) -> SearchAnswer:
        return service.search(SearchRequest("nurse"))

    with ThreadPoolExecutor(8) as visitors:
        answers = visitors.map(search, range(SEARCHES))
        for version in range(1, VERSIONS):
            publish(version)
            service.refresh()
        answers = list(answers)

    for answer in [*answers, service.search(SearchRequest("nurse"))]:
        version = (answer.indexed_at - NOW) // timedelta(hours=1)
        assert answer.result.total == version + 1
        assert all(hit.document.id.startswith(f"v{version}-") for hit in answer.result.hits)
    assert service.status().indexed_at == NOW + timedelta(hours=VERSIONS - 1)
