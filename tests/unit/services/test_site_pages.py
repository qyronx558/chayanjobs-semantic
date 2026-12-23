import httpx
import pytest

from chayan_semantic.modules.documents import Kind
from chayan_semantic.services.site_pages import SitePagesError, read_site_pages

GUIDE = {
    "kind": "guide",
    "id": "documents",
    "title": "Documents checklist",
    "url": "/docs/documents",
    "secondary": "Guides",
    "body": "What to carry",
}


def answering(status: int, body: object) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status, json=body))


def test_guides_and_tools_are_read_from_the_website() -> None:
    asked: list[str] = []

    def website(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(200, json={"items": [GUIDE]})

    (guide,) = read_site_pages("https://site.example/", httpx.MockTransport(website))
    assert asked == ["https://site.example/api/content/static"]
    assert (guide.kind, guide.id, guide.url) == (Kind.GUIDE, "documents", "/docs/documents")


def test_posts_are_never_taken_from_the_page_list() -> None:
    assert (
        read_site_pages("https://site.example", answering(200, {"items": [{**GUIDE, "kind": "job"}]})) == []
    )


@pytest.mark.parametrize(("status", "body"), [(500, {}), (200, {}), (200, {"items": [{"kind": "guide"}]})])
def test_an_unusable_answer_is_an_error(status: int, body: object) -> None:
    with pytest.raises(SitePagesError, match=r"https://site\.example"):
        read_site_pages("https://site.example", answering(status, body))
