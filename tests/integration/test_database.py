"""The real queries against a real PostgreSQL."""

from datetime import UTC, datetime

import psycopg
import pytest

from chayan_semantic.modules.documents import Document, Kind
from chayan_semantic.services.database import STORED_BODY_CHARS, read_documents
from tests.postgres import Website

TABLES = {
    "Job": (Kind.JOB, "/apply/x-slug"),
    "PrivateJob": (Kind.PRIVATE_JOB, "/private-jobs/x-slug"),
    "Result": (Kind.RESULT, "/result/x-slug"),
    "AdmitCard": (Kind.ADMIT_CARD, "/admit-card/x-slug"),
    "AnswerKey": (Kind.ANSWER_KEY, "/answer-key/x-slug"),
    "Syllabus": (Kind.SYLLABUS, "/syllabus/x-slug"),
    "Admission": (Kind.ADMISSION, "/admission/x-slug"),
    "Notification": (Kind.NOTIFICATION, "/notifications"),
    "BlogPost": (Kind.BLOG, "/blog/x-slug"),
}
MODERATED = [table for table in TABLES if table != "Notification"]
MANY = 1000


def read(website: Website, max_feed_jobs: int = MANY) -> list[Document]:
    return read_documents(website.url, max_feed_jobs)


def ids(website: Website, max_feed_jobs: int = MANY) -> list[str]:
    """Ids of the posts, without the companies that come along with their jobs."""
    return [d.id for d in read(website, max_feed_jobs) if d.kind is not Kind.COMPANY]


def test_every_kind_of_post_is_read_with_its_address(website: Website) -> None:
    for table in TABLES:
        website.add(table, "x")
    acme = (Kind.COMPANY, "/companies/acme")
    assert [(document.kind, document.url) for document in read(website)] == [*TABLES.values(), acme]


@pytest.mark.parametrize("moderation", ["PENDING", "REJECTED"])
def test_unapproved_posts_are_never_read(website: Website, moderation: str) -> None:
    for table in MODERATED:
        website.add(table, "x", moderation=moderation)
    assert ids(website) == []


def test_drafts_and_inactive_private_jobs_are_never_read(website: Website) -> None:
    website.add("BlogPost", "draft", published=False)
    website.add("PrivateJob", "closed", status="CLOSED")
    assert ids(website) == []


def test_only_the_newest_feed_jobs_are_read_but_every_manual_one(website: Website) -> None:
    website.add("PrivateJob", "manual", createdAt=datetime(2020, 1, 1))
    for day in (1, 2, 3):
        website.add("PrivateJob", f"feed{day}", feedId="feed", createdAt=datetime(2026, 1, day))
    website.add("PrivateJob", "hidden", feedId="feed", status="CLOSED", createdAt=datetime(2026, 1, 4))
    assert ids(website, max_feed_jobs=2) == ["feed2", "feed3", "manual"]


def test_an_expired_job_closed_no_later_than_its_last_change(website: Website) -> None:
    deadline, changed = datetime(2026, 12, 30), datetime(2026, 12, 10)
    website.add("Job", "active", lastDate=deadline, updatedAt=changed)
    website.add("Job", "expired", lastDate=deadline, updatedAt=changed, status="EXPIRED")
    website.add("Job", "undated", updatedAt=changed, status="EXPIRED")
    closes = {document.id: document.closes_at for document in read(website)}
    assert closes == {
        "active": deadline.replace(tzinfo=UTC),
        "expired": changed.replace(tzinfo=UTC),
        "undated": changed.replace(tzinfo=UTC),
    }


def test_the_details_of_a_job_become_searchable_text(website: Website) -> None:
    website.add(
        "Job",
        "a",
        title="Technician &amp; Helper | ChayanJobs",
        stateId="state",
        education="ITI",
        summary="<p>9,000 posts</p>",
        salary="Level 2",
    )
    (job,) = read(website)
    assert job.title == "Technician & Helper"
    assert job.secondary == "Indian Railways Bihar Technical ITI"
    assert job.body == "9,000 posts . Level 2"
    assert job.created_at == datetime(2026, 12, 1, tzinfo=UTC)


def test_the_details_of_a_private_job_become_searchable_text(website: Website) -> None:
    website.add(
        "PrivateJob",
        "a",
        city="Pune",
        skills=["python", "sql"],
        isFresherFriendly=True,
        isWalkIn=True,
        remotePolicy="REMOTE",
    )
    assert read(website)[0].secondary == "Acme Pune python sql fresher walk in remote"


def companies(website: Website) -> list[str]:
    return [document.title for document in read(website) if document.kind is Kind.COMPANY]


def test_a_company_is_read_when_its_page_has_something_to_show(website: Website) -> None:
    assert companies(website) == []
    website.add("PrivateJob", "closed", status="CLOSED")
    website.add("PrivateJob", "pending", moderation="PENDING")
    assert companies(website) == []
    website.add("PrivateJob", "open")
    assert companies(website) == ["Acme"]


def test_long_texts_are_cut(website: Website) -> None:
    website.add("BlogPost", "a", content="x" * (STORED_BODY_CHARS + 1))
    assert len(read(website)[0].body) == STORED_BODY_CHARS


def test_an_unreachable_database_is_an_error_and_not_an_empty_one() -> None:
    with pytest.raises(psycopg.OperationalError):
        read_documents("postgresql://nobody@127.0.0.1:1/none", MANY)
