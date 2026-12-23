"""What the website relies on. If a test here fails, change the website before deploying this service."""

import pytest

from chayan_semantic.api.app import create_app
from chayan_semantic.config import Settings
from chayan_semantic.services.search_service import SearchService
from tests.support import MemoryStore, WordEmbedder

KINDS = (
    "job private_job result admit_card answer_key syllabus admission notification blog company guide tool"
).split()


@pytest.fixture
def schema(settings: Settings, memory_store: MemoryStore, embedder: WordEmbedder) -> dict:
    return create_app(settings, SearchService(memory_store, embedder)).openapi()


def test_the_endpoints(schema: dict) -> None:
    methods = {path: list(operations) for path, operations in schema["paths"].items()}
    assert methods == {
        "/healthz": ["get"],
        "/v1/search": ["get"],
        "/v1/related/{kind}/{document_id}": ["get"],
    }


def test_the_search_parameters(schema: dict) -> None:
    parameters = schema["paths"]["/v1/search"]["get"]["parameters"]
    assert {parameter["name"] for parameter in parameters if parameter["required"]} == {"q"}
    assert {parameter["name"] for parameter in parameters} == {
        *("q", "kind", "sort", "since", "open", "offset", "limit")
    }


def test_the_related_parameters(schema: dict) -> None:
    parameters = schema["paths"]["/v1/related/{kind}/{document_id}"]["get"]["parameters"]
    assert {parameter["name"] for parameter in parameters} == {"kind", "document_id", "among", "limit"}


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ("SearchBody", {"indexed_at", "total", "facets", "hits"}),
        ("RelatedBody", {"hits"}),
        ("HitBody", {"kind", "id", "title", "url", "score"}),
        ("HealthBody", {"documents", "indexed_at"}),
    ],
)
def test_the_answers(body: str, fields: set[str], schema: dict) -> None:
    definition = schema["components"]["schemas"][body]
    assert set(definition["properties"]) == set(definition["required"]) == fields


def test_the_accepted_words(schema: dict) -> None:
    assert schema["components"]["schemas"]["Kind"]["enum"] == KINDS
    assert schema["components"]["schemas"]["Sort"]["enum"] == ["relevance", "latest", "deadline"]
