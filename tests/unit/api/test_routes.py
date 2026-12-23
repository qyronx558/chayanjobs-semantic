"""The endpoints alone, in front of a service that only records what it is asked."""

from collections.abc import Iterator
from contextlib import nullcontext
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from chayan_semantic.api.app import create_app
from chayan_semantic.api.routes import MAX_LIMIT, MAX_OFFSET, MAX_QUERY_CHARS
from chayan_semantic.config import Settings
from chayan_semantic.modules.engine import SearchResult
from chayan_semantic.services.search_service import (
    DocumentNotFoundError,
    Hit,
    IndexNotReadyError,
    IndexStatus,
    Kind,
    SearchAnswer,
    SearchRequest,
    Sort,
)
from tests.support import NOW, document

HIT = Hit(document("a", "Railway", secondary="private note", body="long text"), 1.25)


class RecordingService:
    def __init__(self) -> None:
        self.asked: list[object] = []
        self.failure: Exception | None = None

    def kept_fresh(self, interval_seconds: float) -> nullcontext[None]:
        return nullcontext()

    def _record(self, question: object) -> None:
        self.asked.append(question)
        if self.failure:
            raise self.failure

    def search(self, request: SearchRequest) -> SearchAnswer:
        self._record(request)
        return SearchAnswer(NOW, SearchResult(1, {Kind.JOB: 1}, [HIT]))

    def related(self, kind: Kind, document_id: str, limit: int, among: list[Kind]) -> list[Hit]:
        self._record((kind, document_id, limit, among))
        return [HIT]

    def status(self) -> IndexStatus:
        self._record("status")
        return IndexStatus(7, NOW)


@pytest.fixture
def service() -> RecordingService:
    return RecordingService()


@pytest.fixture
def client(service: RecordingService) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, api_keys="", allow_anonymous=True)
    with TestClient(create_app(settings, service)) as client:  # type: ignore[arg-type]
        yield client


def test_search_defaults(client: TestClient, service: RecordingService) -> None:
    client.get("/v1/search", params={"q": "nurse"})
    assert service.asked == [SearchRequest("nurse")]


def test_every_search_option_reaches_the_service(client: TestClient, service: RecordingService) -> None:
    options = {"kind": "result", "sort": "deadline", "since": "2026-01-02T00:00:00Z", "open": "true"}
    client.get("/v1/search", params={"q": "nurse", **options, "offset": 24, "limit": 5})
    since = datetime(2026, 1, 2, tzinfo=UTC)
    assert service.asked == [SearchRequest("nurse", Kind.RESULT, Sort.DEADLINE, since, True, 24, 5)]


def test_a_search_answer_only_holds_what_the_website_needs(client: TestClient) -> None:
    assert client.get("/v1/search?q=nurse").json() == {
        "indexed_at": "2026-12-20T00:00:00Z",
        "total": 1,
        "facets": {"job": 1},
        "hits": [{"kind": "job", "id": "a", "title": "Railway", "url": "/job/a", "score": 1.25}],
    }


def test_related_and_health(client: TestClient, service: RecordingService) -> None:
    assert (
        client.get("/v1/related/private_job/x?limit=3&among=guide&among=tool").json()["hits"][0]["id"] == "a"
    )
    assert client.get("/healthz").json() == {"documents": 7, "indexed_at": "2026-12-20T00:00:00Z"}
    assert service.asked == [(Kind.PRIVATE_JOB, "x", 3, [Kind.GUIDE, Kind.TOOL]), "status"]


@pytest.mark.parametrize(
    ("allowed", "refused"),
    [
        ({"q": "a" * MAX_QUERY_CHARS}, {"q": "a" * (MAX_QUERY_CHARS + 1)}),
        ({"limit": 1}, {"limit": 0}),
        ({"limit": MAX_LIMIT}, {"limit": MAX_LIMIT + 1}),
        ({"offset": 0}, {"offset": -1}),
        ({"offset": MAX_OFFSET}, {"offset": MAX_OFFSET + 1}),
        ({"since": "2026-01-01T00:00:00+05:30"}, {"since": "2026-01-01T00:00:00"}),
        ({"kind": "job"}, {"kind": "podcast"}),
        ({"sort": "latest"}, {"sort": "random"}),
    ],
)
def test_limits_are_checked_before_the_service_is_asked(
    allowed: dict[str, object], refused: dict[str, object], client: TestClient, service: RecordingService
) -> None:
    assert client.get("/v1/search", params={"q": "nurse", **allowed}).status_code == 200
    assert client.get("/v1/search", params={"q": "nurse", **refused}).status_code == 422
    assert len(service.asked) == 1


@pytest.mark.parametrize(
    ("failure", "status"), [(IndexNotReadyError("no index"), 503), (DocumentNotFoundError("no job"), 404)]
)
def test_service_errors_become_status_codes(
    failure: Exception, status: int, client: TestClient, service: RecordingService
) -> None:
    service.failure = failure
    response = client.get("/v1/related/job/a")
    assert response.status_code == status
    assert response.json() == {"detail": str(failure)}


def test_nothing_can_be_written(client: TestClient) -> None:
    assert client.post("/v1/search?q=a").status_code == 405
    assert client.delete("/v1/related/job/a").status_code == 405
