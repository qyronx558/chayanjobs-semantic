from datetime import timedelta

import pytest

from chayan_semantic.modules.documents import Kind
from chayan_semantic.modules.engine import SearchEngine, SearchRequest, Sort
from chayan_semantic.modules.snapshot import SnapshotError
from tests.support import NOW, WordEmbedder, document, engine_of, snapshot_of

FILLER = [document(f"filler{i}", f"Filler{i} notice{i} words{i}", Kind.BLOG) for i in range(12)]


def ids(engine: SearchEngine, query: str, **options: object) -> list[str]:
    return [hit.document.id for hit in engine.search(SearchRequest(query, **options), now=NOW).hits]


def test_a_misspelt_word_still_finds_its_document() -> None:
    engine = engine_of(document("a", "Railway Technician"), document("b", "Bank Clerk"), *FILLER)
    assert ids(engine, "railwy") == ["a"]


def test_a_half_typed_word_does_not_outrank_the_complete_word() -> None:
    engine = engine_of(
        document("enterprise", "Account Manager Enterprise"),
        document("software", "Software Engineer"),
        *FILLER,
    )
    assert ids(engine, "sofware en")[0] == "software"


def test_documents_matching_every_word_come_first() -> None:
    engine = engine_of(document("one", "SSC MTS"), document("both", "SSC CGL Tier 1"), *FILLER)
    assert ids(engine, "ssc cgl")[0] == "both"


def test_the_content_type_in_the_query_decides_between_equal_titles() -> None:
    engine = engine_of(
        document("job", "SSC CGL 2026"), document("card", "SSC CGL 2026", Kind.ADMIT_CARD), *FILLER
    )
    assert ids(engine, "ssc cgl admit card")[0] == "card"
    assert ids(engine, "ssc cgl bharti")[0] == "job"


def test_open_and_newer_documents_win_between_equal_titles() -> None:
    engine = engine_of(
        document("closed", "UPSC NDA", closes_at=NOW - timedelta(days=1)),
        document("old", "UPSC NDA", created_at=NOW - timedelta(days=400)),
        document("new", "UPSC NDA", closes_at=NOW + timedelta(days=9)),
        *FILLER,
    )
    assert ids(engine, "upsc nda")[0] == "new"
    assert ids(engine, "upsc nda")[-1] == "closed" or ids(engine, "upsc nda")[-1] == "old"


@pytest.mark.parametrize("query", ["", "   ", "zzqqxxw", "?!"])
def test_a_query_without_matches_returns_nothing(query: str) -> None:
    assert ids(engine_of(document("a", "Railway Technician"), *FILLER), query) == []


def test_an_empty_index_returns_nothing() -> None:
    embedder = WordEmbedder()
    empty = snapshot_of([document("a", "Railway")], embedder)
    engine = SearchEngine(type(empty)([], empty.vectors[:0], empty.model_id, NOW), embedder)
    assert ids(engine, "railway") == []


def test_facets_ignore_the_kind_filter_but_the_total_does_not() -> None:
    engine = engine_of(document("job", "RRB NTPC"), document("result", "RRB NTPC", Kind.RESULT), *FILLER)
    result = engine.search(SearchRequest("rrb ntpc", kind=Kind.JOB), now=NOW)
    assert result.total == 1
    assert (result.facets[Kind.JOB], result.facets[Kind.RESULT], result.facets[Kind.BLOG]) == (1, 1, 0)


def test_open_only_needs_a_future_deadline_for_kinds_that_have_one() -> None:
    engine = engine_of(
        document("closed", "RRB NTPC", closes_at=NOW - timedelta(seconds=1)),
        document("open", "RRB NTPC", closes_at=NOW),
        document("undated", "RRB NTPC"),
        document("result", "RRB NTPC", Kind.RESULT),
        *FILLER,
    )
    assert set(ids(engine, "rrb ntpc", open_only=True)) == {"open", "result"}


def test_created_since_leaves_out_older_documents() -> None:
    engine = engine_of(
        document("old", "RRB NTPC", created_at=NOW - timedelta(days=8)), document("new", "RRB NTPC"), *FILLER
    )
    assert ids(engine, "rrb ntpc", created_since=NOW - timedelta(days=7)) == ["new"]


def test_sorting_by_date_and_by_deadline() -> None:
    engine = engine_of(
        document("a", "NDA", created_at=NOW - timedelta(days=3), closes_at=NOW + timedelta(days=1)),
        document("b", "NDA", created_at=NOW - timedelta(days=1), closes_at=NOW + timedelta(days=5)),
        document("c", "NDA", created_at=NOW - timedelta(days=2), closes_at=NOW - timedelta(days=5)),
        *FILLER,
    )
    assert ids(engine, "nda", sort=Sort.LATEST) == ["b", "c", "a"]
    assert ids(engine, "nda", sort=Sort.DEADLINE) == ["a", "b", "c"]


def test_pages_do_not_overlap_and_cover_everything() -> None:
    engine = engine_of(*[document(str(i), f"NDA exam{i}") for i in range(5)], *FILLER)
    pages = [ids(engine, "nda", offset=offset, limit=2) for offset in (0, 2, 4, 6)]
    assert [len(page) for page in pages] == [2, 2, 1, 0]
    assert len({id for page in pages for id in page}) == 5


def test_related_returns_open_documents_of_the_same_kind_without_itself() -> None:
    engine = engine_of(
        document("a", "Railway Technician Mumbai"),
        document("near", "Railway Technician Delhi"),
        document("closed", "Railway Technician Pune", closes_at=NOW - timedelta(days=1)),
        document("result", "Railway Technician Mumbai", Kind.RESULT),
        *FILLER,
    )
    assert [hit.document.id for hit in engine.related(Kind.JOB, "a", 5, now=NOW)] == ["near"]
    with pytest.raises(KeyError):
        engine.related(Kind.JOB, "missing", 5)


def test_related_can_look_among_other_kinds() -> None:
    engine = engine_of(
        document("a", "Railway Technician Mumbai"),
        document("near", "Railway Technician Delhi"),
        document("result", "Railway Technician Mumbai", Kind.RESULT),
        document("guide", "Railway Technician Guide", Kind.GUIDE),
        *FILLER,
    )
    found = engine.related(Kind.JOB, "a", 5, among=[Kind.RESULT, Kind.GUIDE], now=NOW)
    assert {hit.document.id for hit in found} == {"result", "guide"}


def test_an_index_from_another_model_is_refused() -> None:
    snapshot = snapshot_of([document("a", "Railway")], WordEmbedder())
    other = WordEmbedder()
    other.model_id = "other"
    with pytest.raises(SnapshotError):
        SearchEngine(snapshot, other)


def test_a_word_for_jobs_lifts_an_older_job_above_a_newer_article() -> None:
    engine = engine_of(
        document("job", "NDA", created_at=NOW - timedelta(days=45)),
        document("article", "NDA", Kind.BLOG, created_at=NOW),
        *FILLER,
    )
    assert ids(engine, "nda") == ["article", "job"]
    assert ids(engine, "nda bharti") == ["job", "article"]


def test_a_document_is_not_ranked_as_closed_at_its_deadline() -> None:
    engine = engine_of(document("closing", "NDA", closes_at=NOW), document("undated", "NDA"), *FILLER)
    closing, undated = engine.search(SearchRequest("nda"), now=NOW).hits
    assert closing.score == undated.score
