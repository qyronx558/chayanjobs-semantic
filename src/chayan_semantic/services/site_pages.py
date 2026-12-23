"""Reads guides and tools. They are pages in the website's code, not rows in its database."""

import httpx
from pydantic import BaseModel, ValidationError

from chayan_semantic.modules.documents import Document, Kind

SITE_PAGE_KINDS = frozenset({Kind.GUIDE, Kind.TOOL})
SITE_PAGES_PATH = "/api/content/static"
TIMEOUT_SECONDS = 30


class SitePagesError(Exception):
    pass


class _Page(BaseModel):
    kind: Kind
    id: str
    title: str
    url: str
    secondary: str
    body: str


class _Pages(BaseModel):
    items: list[_Page]


def read_site_pages(site_url: str, transport: httpx.BaseTransport | None = None) -> list[Document]:
    url = f"{site_url.rstrip('/')}{SITE_PAGES_PATH}"
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=True, transport=transport) as client:
            pages = _Pages.model_validate_json(client.get(url).raise_for_status().content)
    except (httpx.HTTPError, httpx.InvalidURL, ValidationError) as error:
        raise SitePagesError(f"Could not read guides and tools from {url}: {error}") from error
    return [Document(**page.model_dump()) for page in pages.items if page.kind in SITE_PAGE_KINDS]
