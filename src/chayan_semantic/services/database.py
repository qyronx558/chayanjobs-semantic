"""Reads the public content of the ChayanJobs website database. Never writes to it."""

import html
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from chayan_semantic.modules.documents import Document, Kind

CONNECT_TIMEOUT_SECONDS = 30
LIBPQ_OPTIONS = {"sslmode", "channel_binding", "sslrootcert", "options"}
STORED_BODY_CHARS = 2000

_TAG = re.compile(r"<[^>]*>")
_SITE_SUFFIX = re.compile(r"\s*\|\s*(?:chayan\s?jobs|sarkari result)\s*$", re.IGNORECASE)
_SPACE = re.compile(r"\s+")

_PATHS = {
    Kind.JOB: "/apply",
    Kind.PRIVATE_JOB: "/private-jobs",
    Kind.RESULT: "/result",
    Kind.ADMIT_CARD: "/admit-card",
    Kind.ANSWER_KEY: "/answer-key",
    Kind.SYLLABUS: "/syllabus",
    Kind.ADMISSION: "/admission",
    Kind.BLOG: "/blog",
    Kind.COMPANY: "/companies",
}

_JOBS = """
SELECT j.id, j.title, j.slug, j."createdAt" AS created_at,
       CASE WHEN j.status = 'EXPIRED' THEN LEAST(j."lastDate", j."updatedAt")
            ELSE j."lastDate" END AS closes_at,
       concat_ws(' ', d.name, s.name, c.name, j.location, j."advertisementNo", j.education) AS secondary,
       concat_ws('. ', j.summary, j."selectionProcess", j.salary, j."ageLimit", j."howToApply") AS body
FROM "Job" j
JOIN "Department" d ON d.id = j."departmentId"
JOIN "Category" c ON c.id = j."categoryId"
LEFT JOIN "State" s ON s.id = j."stateId"
WHERE j.moderation = 'APPROVED'
ORDER BY j.id
"""

_PRIVATE_JOBS = """
SELECT p.id, p.title, p.slug, p."createdAt" AS created_at, p."lastDate" AS closes_at,
       concat_ws(' ', co.name, p.location, p.city, p.category, p.qualification, p.experience,
                 array_to_string(p.skills, ' '),
                 CASE WHEN p."isFresherFriendly" THEN 'fresher' END,
                 CASE WHEN p."isWalkIn" THEN 'walk in' END,
                 CASE WHEN p."remotePolicy"::text = 'REMOTE' THEN 'remote' END) AS secondary,
       p.description AS body
FROM "PrivateJob" p
JOIN "Company" co ON co.id = p."companyId"
WHERE p.moderation = 'APPROVED' AND p.status = 'ACTIVE'
  AND (p."feedId" IS NULL OR p.id IN (
        SELECT id FROM "PrivateJob"
        WHERE "feedId" IS NOT NULL AND moderation = 'APPROVED' AND status = 'ACTIVE'
        ORDER BY "createdAt" DESC LIMIT %(max_feed_jobs)s))
ORDER BY p.id
"""

_EXAM_PAGES = """
SELECT x.id, x.title, x.slug, x."createdAt" AS created_at, {closes_at} AS closes_at,
       concat_ws(' ', d.name, c.name) AS secondary, {body} AS body
FROM "{table}" x
JOIN "Department" d ON d.id = x."departmentId"
JOIN "Category" c ON c.id = x."categoryId"
WHERE x.moderation = 'APPROVED'
ORDER BY x.id
"""

_NOTIFICATIONS = """
SELECT n.id, n.title, n.slug, n."createdAt" AS created_at, NULL AS closes_at,
       concat_ws(' ', c.name, n.type) AS secondary, n.content AS body
FROM "Notification" n
JOIN "Category" c ON c.id = n."categoryId"
ORDER BY n.id
"""

_BLOGS = """
SELECT b.id, b.title, b.slug, b."createdAt" AS created_at, NULL AS closes_at,
       concat_ws(' ', c.name, b.tags) AS secondary, concat_ws('. ', b.excerpt, b.content) AS body
FROM "BlogPost" b
LEFT JOIN "BlogCategory" c ON c.id = b."categoryId"
WHERE b.published AND b.moderation = 'APPROVED'
ORDER BY b.id
"""

_COMPANIES = """
SELECT co.id, co.name AS title, co.slug, co."createdAt" AS created_at, NULL AS closes_at,
       concat_ws(' ', co.industry, co.hq) AS secondary, co.description AS body
FROM "Company" co
WHERE co.description <> '' OR EXISTS (
    SELECT FROM "PrivateJob" p
    WHERE p."companyId" = co.id AND p.moderation = 'APPROVED' AND p.status = 'ACTIVE')
ORDER BY co.id
"""


def _exam_pages(table: str, closes_at: str = "NULL", body: str = "x.description") -> str:
    return _EXAM_PAGES.format(table=table, closes_at=closes_at, body=body)


_QUERIES = {
    Kind.JOB: _JOBS,
    Kind.PRIVATE_JOB: _PRIVATE_JOBS,
    Kind.RESULT: _exam_pages("Result"),
    Kind.ADMIT_CARD: _exam_pages("AdmitCard"),
    Kind.ANSWER_KEY: _exam_pages("AnswerKey"),
    Kind.SYLLABUS: _exam_pages("Syllabus", body="concat_ws('. ', x.description, x.subjects)"),
    Kind.ADMISSION: _exam_pages("Admission", closes_at='x."lastDate"'),
    Kind.NOTIFICATION: _NOTIFICATIONS,
    Kind.BLOG: _BLOGS,
    Kind.COMPANY: _COMPANIES,
}


def read_documents(database_url: str, max_feed_jobs: int) -> list[Document]:
    conninfo, schema = parse_prisma_url(database_url)
    with psycopg.connect(
        conninfo, connect_timeout=CONNECT_TIMEOUT_SECONDS, row_factory=dict_row
    ) as connection:
        connection.read_only = True
        connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        connection.execute("SELECT set_config('search_path', %s, true)", (schema,))
        rows_by_kind = {
            kind: connection.execute(query, {"max_feed_jobs": max_feed_jobs}).fetchall()
            for kind, query in _QUERIES.items()
        }
    return [document for kind, rows in rows_by_kind.items() for document in _documents(kind, rows)]


def parse_prisma_url(url: str) -> tuple[str, str]:
    """Returns a libpq connection string and the schema.

    Prisma accepts options and unescaped passwords that libpq rejects.
    """
    parts = urlsplit(url)
    options = dict(parse_qsl(parts.query))
    conninfo = make_conninfo(
        host=parts.hostname,
        port=parts.port,
        user=unquote(parts.username or ""),
        password=unquote(parts.password or ""),
        dbname=unquote(parts.path.lstrip("/")),
        **{name: value for name, value in options.items() if name in LIBPQ_OPTIONS},
    )
    return conninfo, options.get("schema", "public")


def plain_text(markup: str | None) -> str:
    return _SPACE.sub(" ", html.unescape(_TAG.sub(" ", markup or ""))).strip()


def _documents(kind: Kind, rows: Iterable[Mapping[str, Any]]) -> Iterable[Document]:
    for row in rows:
        yield Document(
            kind=kind,
            id=row["id"],
            title=_SITE_SUFFIX.sub("", plain_text(row["title"])),
            url=f"{_PATHS[kind]}/{row['slug']}" if kind in _PATHS else "/notifications",
            secondary=plain_text(row["secondary"]),
            body=plain_text(row["body"])[:STORED_BODY_CHARS],
            created_at=_as_utc(row["created_at"]),
            closes_at=_as_utc(row["closes_at"]),
        )


def _as_utc(moment: datetime | None) -> datetime | None:
    """Prisma stores UTC in columns without a time zone."""
    return moment.replace(tzinfo=UTC) if moment else None
