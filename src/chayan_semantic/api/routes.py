"""Endpoints. Handlers are plain functions, so FastAPI runs them in its thread pool."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime

from chayan_semantic.api.schemas import HealthBody, RelatedBody, SearchBody
from chayan_semantic.services.search_service import Kind, SearchRequest, SearchService, Sort

MAX_QUERY_CHARS = 200
MAX_LIMIT = 100
MAX_OFFSET = 10_000

health_router = APIRouter()
search_router = APIRouter(prefix="/v1")


def _search_service(request: Request) -> SearchService:
    service: SearchService = request.app.state.search_service
    return service


Service = Annotated[SearchService, Depends(_search_service)]


@health_router.get("/healthz")
def health(service: Service) -> HealthBody:
    return HealthBody.of(service.status())


@search_router.get("/search")
def search(
    service: Service,
    q: Annotated[str, Query(max_length=MAX_QUERY_CHARS)],
    kind: Kind | None = None,
    sort: Sort = Sort.RELEVANCE,
    since: AwareDatetime | None = None,
    open: bool = False,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = 12,
) -> SearchBody:
    return SearchBody.of(service.search(SearchRequest(q, kind, sort, since, open, offset, limit)))


@search_router.get("/related/{kind}/{document_id}")
def related(
    service: Service,
    kind: Kind,
    document_id: str,
    among: Annotated[list[Kind], Query()] = [],  # noqa: B006
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = 6,
) -> RelatedBody:
    return RelatedBody.of(service.related(kind, document_id, limit, among))
