"""Ranks documents by combining keyword matching with the meaning of the query."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

from chayan_semantic.modules.documents import Document, Kind
from chayan_semantic.modules.embedding import Embedder, Vectors
from chayan_semantic.modules.lexical import LexicalIndex
from chayan_semantic.modules.snapshot import Snapshot, SnapshotError
from chayan_semantic.modules.text import tokenize

KINDS_WITH_DEADLINE = (Kind.JOB, Kind.PRIVATE_JOB, Kind.ADMISSION)

SEMANTIC_MIN_QUERY_CHARS = 3
SEMANTIC_MATCH_GAP = 0.052
SEMANTIC_FULL_GAP = 0.08
LEXICAL_MATCH_SHARE = 0.25

LEXICAL_WEIGHT = 1.0
SEMANTIC_WEIGHT = 0.6
FRESHNESS_WEIGHT = 0.2
CLOSED_PENALTY = 0.15
FRESHNESS_HALF_LIFE_DAYS = 45

JOB_INTENT_TERMS = {"job", "recruitment"}
JOB_KINDS = (Kind.JOB, Kind.PRIVATE_JOB)
JOB_INTENT_BOOST = 0.25

RELATED_MIN_GAP = 0.04
SECONDS_PER_DAY = 86_400

Floats = NDArray[np.float32]
Mask = NDArray[np.bool_]


class Sort(StrEnum):
    RELEVANCE = "relevance"
    LATEST = "latest"
    DEADLINE = "deadline"


@dataclass(frozen=True)
class SearchRequest:
    query: str
    kind: Kind | None = None
    sort: Sort = Sort.RELEVANCE
    created_since: datetime | None = None
    open_only: bool = False
    offset: int = 0
    limit: int = 12


@dataclass(frozen=True)
class Hit:
    document: Document
    score: float


@dataclass(frozen=True)
class SearchResult:
    total: int = 0
    facets: dict[Kind, int] = field(default_factory=dict)
    hits: list[Hit] = field(default_factory=list)


class SearchEngine:
    """Answers queries over one snapshot. Immutable, so any number of threads can share it."""

    def __init__(self, snapshot: Snapshot, embedder: Embedder) -> None:
        if snapshot.model_id != embedder.model_id:
            raise SnapshotError(f"Snapshot was built with {snapshot.model_id}, not {embedder.model_id}")
        self.indexed_at = snapshot.created_at
        self._documents = snapshot.documents
        self._vectors: Vectors = snapshot.vectors
        self._embedder = embedder
        self._lexical = LexicalIndex(snapshot.documents)
        self._positions = {document.key: i for i, document in enumerate(snapshot.documents)}
        self._kinds = np.array([document.kind.value for document in snapshot.documents])
        self._created = _timestamps([d.created_at for d in snapshot.documents], missing=0.0)
        self._closes = _timestamps([d.closes_at for d in snapshot.documents], missing=np.inf)
        self._has_deadline = np.isfinite(self._closes)
        self._is_job = np.isin(self._kinds, [kind.value for kind in JOB_KINDS])
        self._needs_deadline = np.isin(self._kinds, [kind.value for kind in KINDS_WITH_DEADLINE])

    def __len__(self) -> int:
        return len(self._documents)

    def search(self, request: SearchRequest, now: datetime | None = None) -> SearchResult:
        query = " ".join(request.query.split())
        if not query or not self._documents:
            return SearchResult()
        timestamp = (now or datetime.now(UTC)).timestamp()
        relevance, matches = self._match(query)
        matches &= self._filter(request, timestamp)
        facets = {kind: int(np.count_nonzero(matches & (self._kinds == kind.value))) for kind in Kind}
        if request.kind:
            matches &= self._kinds == request.kind.value
        scores = relevance + self._timeliness(timestamp) + self._intent(query)
        candidates = np.flatnonzero(matches)
        ordered = candidates[self._order(candidates, scores, request.sort, timestamp)]
        page = ordered[request.offset : request.offset + request.limit]
        return SearchResult(total=len(ordered), facets=facets, hits=self._hits(page, scores))

    def related(
        self,
        kind: Kind,
        document_id: str,
        limit: int,
        among: Collection[Kind] = (),
        now: datetime | None = None,
    ) -> list[Hit]:
        """Open documents about the same thing, of the same kind unless `among` names others.

        Raises KeyError if the id is unknown.
        """
        position = self._positions[f"{kind}:{document_id}"]
        timestamp = (now or datetime.now(UTC)).timestamp()
        gaps = _gap_above_median(self._vectors @ self._vectors[position])
        wanted = np.isin(self._kinds, [other.value for other in among or (kind,)])
        eligible = wanted & (gaps >= RELATED_MIN_GAP) & (self._closes >= timestamp)
        eligible[position] = False
        candidates = np.flatnonzero(eligible)
        nearest = candidates[np.argsort(-gaps[candidates], kind="stable")]
        return self._hits(nearest[:limit], gaps)

    def _match(self, query: str) -> tuple[Floats, Mask]:
        lexical = self._lexical.match(query)
        best = float(lexical.scores.max())
        lexical_share = lexical.scores / best * lexical.coverage.max() if best > 0 else lexical.scores
        gaps = self._semantic_gaps(query)
        relevance = LEXICAL_WEIGHT * lexical_share + SEMANTIC_WEIGHT * np.clip(gaps / SEMANTIC_FULL_GAP, 0, 1)
        matches = (
            (lexical.coverage >= 1) | (lexical_share >= LEXICAL_MATCH_SHARE) | (gaps >= SEMANTIC_MATCH_GAP)
        )
        return relevance, matches

    def _semantic_gaps(self, query: str) -> Floats:
        if len(query) < SEMANTIC_MIN_QUERY_CHARS:
            return np.zeros(len(self._documents), dtype=np.float32)
        return _gap_above_median(self._vectors @ self._embedder.embed_query(query))

    def _filter(self, request: SearchRequest, timestamp: float) -> Mask:
        allowed = np.ones(len(self._documents), dtype=bool)
        if request.created_since:
            allowed &= self._created >= request.created_since.timestamp()
        if request.open_only:
            allowed &= ~self._needs_deadline | (self._has_deadline & (self._closes >= timestamp))
        return allowed

    def _timeliness(self, timestamp: float) -> Floats:
        age_in_days = np.maximum(timestamp - self._created, 0) / SECONDS_PER_DAY
        freshness = 0.5 ** (age_in_days / FRESHNESS_HALF_LIFE_DAYS)
        timeliness: Floats = FRESHNESS_WEIGHT * freshness - CLOSED_PENALTY * (self._closes < timestamp)
        return timeliness

    def _intent(self, query: str) -> Floats:
        wants_jobs = not JOB_INTENT_TERMS.isdisjoint(tokenize(query))
        return self._is_job * np.float32(JOB_INTENT_BOOST if wants_jobs else 0)

    def _order(
        self, candidates: NDArray[np.intp], scores: Floats, sort: Sort, timestamp: float
    ) -> NDArray[np.intp]:
        newest, best = -self._created[candidates], -scores[candidates]
        if sort is Sort.LATEST:
            return np.lexsort((best, newest))
        if sort is Sort.DEADLINE:
            closes = self._closes[candidates]
            return np.lexsort((best, np.where(closes < timestamp, np.inf, closes)))
        return np.lexsort((newest, best))

    def _hits(self, positions: NDArray[np.intp], scores: Floats) -> list[Hit]:
        return [Hit(self._documents[i], round(float(scores[i]), 4)) for i in positions]


def _gap_above_median(similarities: Floats) -> Floats:
    """Unrelated text also scores around 0.8, so only the distance from the typical document counts."""
    gaps: Floats = similarities - np.median(similarities)
    return gaps


def _timestamps(moments: Sequence[datetime | None], missing: float) -> NDArray[np.float64]:
    return np.array([moment.timestamp() if moment else missing for moment in moments], dtype=np.float64)
