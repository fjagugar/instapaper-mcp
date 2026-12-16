"""Tests for the add_article tool, through FastMCP's in-memory client (no network)."""

import pytest
from fastmcp.exceptions import ToolError
from instapaper import HTTPRequest, HTTPResponse

from instapaper_mcp.domain import validation
from tests.conftest import FakeAPI, call_tool, json_response

pytestmark = pytest.mark.anyio


@pytest.fixture
def save_api(fake_api: FakeAPI) -> FakeAPI:
    """Make the fake API behave like ``POST /bookmarks``.

    Saving a URL already saved returns the existing bookmark's id, as the real API does.
    """
    ids: dict[str, int] = {}

    def handler(request: HTTPRequest) -> HTTPResponse:
        body = request.json()
        bookmark_id = ids.setdefault(body["url"], len(ids) + 100)
        return json_response(
            {
                "id": bookmark_id,
                "url": body["url"],
                "title": body.get("title"),
                "description": None,
                "progress": {"percentage": 0.0, "timestamp": 0},
                "time": 1700000000,
            }
        )

    fake_api.handler = handler
    return fake_api


async def test_add_with_title(save_api: FakeAPI) -> None:
    result = await call_tool("add_article", {"url": "https://example.com/a", "title": "A"})

    assert result == {
        "id": 100,
        "title": "A",
        "url": "https://example.com/a",
        "description": None,
        "progress": 0.0,
        "tags": [],
    }
    (request,) = save_api.requests
    assert request.method == "POST"
    assert request.url.endswith("/bookmarks")
    assert request.json() == {"url": "https://example.com/a", "title": "A"}


@pytest.mark.parametrize("arguments", [{}, {"title": None}, {"title": ""}])
async def test_add_without_title(save_api: FakeAPI, arguments: dict) -> None:
    result = await call_tool("add_article", {"url": "http://example.com/b", **arguments})

    assert result["title"] is None
    assert save_api.requests[0].json() == {"url": "http://example.com/b"}


async def test_url_is_stripped(save_api: FakeAPI) -> None:
    await call_tool("add_article", {"url": "  https://example.com/c \n"})

    assert save_api.requests[0].json() == {"url": "https://example.com/c"}


async def test_same_url_twice_returns_same_id(save_api: FakeAPI) -> None:
    first = await call_tool("add_article", {"url": "https://example.com/a"})
    second = await call_tool("add_article", {"url": "https://example.com/a"})

    assert first["id"] == second["id"]


@pytest.mark.parametrize(
    "url", ["example.com", "ftp://example.com", "", "   ", "javascript:alert(1)"]
)
async def test_invalid_url(save_api: FakeAPI, url: str) -> None:
    with pytest.raises(ToolError, match="http"):
        await call_tool("add_article", {"url": url})
    assert save_api.requests == []


@pytest.mark.parametrize(
    "arguments",
    [
        {"url": "https://example.com/" + "a" * validation.MAX_URL_LENGTH},
        {"url": "https://example.com/a", "title": "t" * (validation.MAX_TITLE_LENGTH + 1)},
    ],
    ids=["url", "title"],
)
async def test_too_long_is_rejected(save_api: FakeAPI, arguments: dict) -> None:
    with pytest.raises(ToolError, match="at most"):
        await call_tool("add_article", arguments)
    assert save_api.requests == []


async def test_title_at_limit_is_accepted_after_stripping(save_api: FakeAPI) -> None:
    title = "t" * validation.MAX_TITLE_LENGTH
    await call_tool("add_article", {"url": "https://example.com/a", "title": f"  {title}  "})

    assert save_api.requests[0].json()["title"] == title
