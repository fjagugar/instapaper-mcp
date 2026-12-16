"""Unit tests for the use cases, on an in-memory port (no SDK, no FastMCP)."""

import pytest

from instapaper_mcp.domain.errors import (
    ArticleNotFoundError,
    InvalidInputError,
    UnauthorizedError,
)
from instapaper_mcp.domain.models import Article, ArticleList, ArticlePage, Highlight
from instapaper_mcp.domain.services import ReadingListService
from tests.fakes import InMemoryReadingList


def article(article_id: int, *tags: str) -> Article:
    return Article(article_id, f"T{article_id}", f"https://e.com/{article_id}", None, 0.0, tags)


@pytest.fixture
def port() -> InMemoryReadingList:
    port = InMemoryReadingList()
    port.articles[ArticleList.UNREAD] = [article(1, "reading"), article(2), article(3)]
    port.articles[ArticleList.ARCHIVE] = [article(10)]
    port.highlights[1] = [Highlight(5, "passage", "note")]
    return port


@pytest.fixture
def service(port: InMemoryReadingList) -> ReadingListService:
    return ReadingListService(port)


def test_list_unread(service: ReadingListService, port: InMemoryReadingList) -> None:
    page = service.list_unread(limit=2, offset=1)

    assert page == ArticlePage(total=3, articles=(article(2), article(3)))
    assert port.calls == [("list_articles", ArticleList.UNREAD, 2, 1)]


def test_list_archived(service: ReadingListService, port: InMemoryReadingList) -> None:
    page = service.list_archived(limit=25, offset=0)

    assert page.total == 1
    assert port.calls == [("list_articles", ArticleList.ARCHIVE, 25, 0)]


@pytest.mark.parametrize(("limit", "offset"), [(0, 0), (501, 0), (1, -1)])
@pytest.mark.parametrize("method", ["list_unread", "list_archived"])
def test_list_validates_before_calling_port(
    service: ReadingListService, port: InMemoryReadingList, method: str, limit: int, offset: int
) -> None:
    with pytest.raises(InvalidInputError):
        getattr(service, method)(limit, offset)
    assert port.calls == []


def test_save_article_normalizes(service: ReadingListService, port: InMemoryReadingList) -> None:
    saved = service.save_article(" https://e.com/new ", " New ", [" a ", "", "a", "b"])

    assert saved.url == "https://e.com/new"
    assert saved.title == "New"
    assert saved.tags == ("a", "b")
    assert port.calls == [("save_article", "https://e.com/new", "New", ("a", "b"))]


def test_save_article_without_title_or_tags(
    service: ReadingListService, port: InMemoryReadingList
) -> None:
    service.save_article("https://e.com/x", "  ", None)

    assert port.calls == [("save_article", "https://e.com/x", None, ())]


@pytest.mark.parametrize(
    ("url", "title", "tags"),
    [
        ("e.com", None, None),
        ("https://e.com/" + "a" * 2048, None, None),
        ("https://e.com", "t" * 501, None),
        ("https://e.com", None, ["x" * 101]),
    ],
)
def test_save_article_validates_before_calling_port(
    service: ReadingListService,
    port: InMemoryReadingList,
    url: str,
    title: str | None,
    tags: list[str] | None,
) -> None:
    with pytest.raises(InvalidInputError):
        service.save_article(url, title, tags)
    assert port.calls == []


def test_add_tags_returns_all_tags(service: ReadingListService, port: InMemoryReadingList) -> None:
    assert service.add_tags(1, [" new ", "reading", "new"]) == ["reading", "new"]
    assert port.calls == [("add_tags", 1, ("new", "reading"))]


@pytest.mark.parametrize(
    ("article_id", "tags", "message"),
    [
        (0, ["x"], "article_id must be a positive integer (got 0)."),
        (1, [], "tags must contain at least one non-empty tag name."),
        (1, ["", " "], "tags must contain at least one non-empty tag name."),
    ],
)
def test_add_tags_validates_before_calling_port(
    service: ReadingListService,
    port: InMemoryReadingList,
    article_id: int,
    tags: list[str],
    message: str,
) -> None:
    with pytest.raises(InvalidInputError) as excinfo:
        service.add_tags(article_id, tags)
    assert str(excinfo.value) == message
    assert port.calls == []


def test_add_tags_unknown_article(service: ReadingListService) -> None:
    with pytest.raises(ArticleNotFoundError):
        service.add_tags(999, ["x"])


def test_get_highlights(service: ReadingListService, port: InMemoryReadingList) -> None:
    assert service.get_highlights(1) == [Highlight(5, "passage", "note")]
    assert service.get_highlights(2) == []


def test_get_highlights_validates_id(
    service: ReadingListService, port: InMemoryReadingList
) -> None:
    with pytest.raises(InvalidInputError, match="article_id"):
        service.get_highlights(-1)
    assert port.calls == []


def test_port_errors_propagate(service: ReadingListService, port: InMemoryReadingList) -> None:
    port.error = UnauthorizedError()

    with pytest.raises(UnauthorizedError):
        service.list_unread(25, 0)
