"""The MCP tools on an in-memory port: no SDK involved, so the backend is swappable."""

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from instapaper_mcp.api.tools import create_mcp_server
from instapaper_mcp.config import ConfigError
from instapaper_mcp.domain.errors import MSG_RATE_LIMITED, RateLimitedError, UpstreamError
from instapaper_mcp.domain.models import Article, ArticleList, Highlight
from instapaper_mcp.domain.services import ReadingListService
from tests.fakes import InMemoryReadingList

pytestmark = pytest.mark.anyio


@pytest.fixture
def port() -> InMemoryReadingList:
    port = InMemoryReadingList()
    port.articles[ArticleList.UNREAD] = [Article(1, "A", "https://e.com/a", "d", 0.5, ("x",))]
    port.highlights[1] = [Highlight(9, "text", None)]
    return port


async def call(port: InMemoryReadingList, name: str, arguments: dict | None = None) -> object:
    app = create_mcp_server(ReadingListService(port))
    async with Client(app) as client:
        result = await client.call_tool(name, arguments or {})
    return result.structured_content


async def test_list_unread(port: InMemoryReadingList) -> None:
    assert await call(port, "list_unread_articles") == {
        "total": 1,
        "articles": [
            {
                "id": 1,
                "title": "A",
                "url": "https://e.com/a",
                "description": "d",
                "progress": 0.5,
                "tags": ["x"],
            }
        ],
    }


async def test_add_article_and_tags(port: InMemoryReadingList) -> None:
    saved = await call(port, "add_article", {"url": "https://e.com/b", "tags": ["y"]})
    assert saved["tags"] == ["y"]

    tagged = await call(port, "add_tags_to_article", {"article_id": saved["id"], "tags": ["z"]})
    assert tagged == {"article_id": saved["id"], "tags": ["y", "z"]}


async def test_highlights(port: InMemoryReadingList) -> None:
    assert await call(port, "get_article_highlights", {"article_id": 1}) == {
        "article_id": 1,
        "total": 1,
        "highlights": [{"id": 9, "text": "text", "note": None}],
    }


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (RateLimitedError(), MSG_RATE_LIMITED),
        (UpstreamError(402, "quota"), "Instapaper returned an error (HTTP 402): quota."),
        (ConfigError("no token"), "no token"),
    ],
)
async def test_errors_become_tool_errors(
    port: InMemoryReadingList, error: Exception, message: str
) -> None:
    port.error = error

    with pytest.raises(ToolError) as excinfo:
        await call(port, "list_unread_articles")

    assert str(excinfo.value) == message
