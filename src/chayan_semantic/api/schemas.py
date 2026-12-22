"""The JSON bodies the website receives."""

from collections.abc import Sequence
from datetime import datetime

from pydantic import BaseModel

from chayan_semantic.services.search_service import Hit, IndexStatus, Kind, SearchAnswer


class HitBody(BaseModel):
    kind: Kind
    id: str
    title: str
    url: str
    score: float

    @classmethod
    def of(cls, hit: Hit) -> "HitBody":
        document = hit.document
        return cls(
            kind=document.kind, id=document.id, title=document.title, url=document.url, score=hit.score
        )


class SearchBody(BaseModel):
    indexed_at: datetime
    total: int
    facets: dict[Kind, int]
    hits: list[HitBody]

    @classmethod
    def of(cls, answer: SearchAnswer) -> "SearchBody":
        result = answer.result
        return cls(
            indexed_at=answer.indexed_at,
            total=result.total,
            facets=result.facets,
            hits=[HitBody.of(hit) for hit in result.hits],
        )


class RelatedBody(BaseModel):
    hits: list[HitBody]

    @classmethod
    def of(cls, hits: Sequence[Hit]) -> "RelatedBody":
        return cls(hits=[HitBody.of(hit) for hit in hits])


class HealthBody(BaseModel):
    documents: int
    indexed_at: datetime

    @classmethod
    def of(cls, status: IndexStatus) -> "HealthBody":
        return cls(documents=status.documents, indexed_at=status.indexed_at)
