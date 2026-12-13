"""Tests for the get_article_highlights tool (no network)."""

import logging
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from instapaper_mcp import server
from instapaper_mcp.errors import MSG_NOT_FOUND, MSG_TEMPORARY, MSG_UNAUTHORIZED
from tests.conftest import TEST_TOKEN, FakeAPI, call_tool

pytestmark = pytest.mark.anyio


def highlight(
    highlight_id: int,
    text: str,
    note: str | None = None,
    position: int = 0,
    bookmark_id: int = 123,
) -> dict[str, Any]:
    """Build an API highlight object."""
    return {
        "id": highlight_id,
        "bookmark_id": bookmark_id,
        "text": text,
        "note": note,
        "position": position,
        "time": 1700000000 + highlight_id,
    }


async def test_highlights_tool_is_listed() -> None:
    async with Client(server.mcp) as client:
        tools = await client.list_tools()

    assert "get_article_highlights" in {tool.name for tool in tools}


async def test_highlights_happy_path(fake_api: FakeAPI) -> None:
    fake_api.respond_json(
        {
            "highlights": [
                highlight(2, "second passage", note="Good point", position=1),
                highlight(1, "first passage"),
            ]
        }
    )

    result = await call_tool("get_article_highlights", {"article_id": 123})

    assert result == {
        "article_id": 123,
        "total": 2,
        "highlights": [
            {
                "id": 2,
                "text": "second passage",
                "note": "Good point",
                "position": 1,
                "time": 1700000002,
            },
            {"id": 1, "text": "first passage", "note": None, "position": 0, "time": 1700000001},
        ],
    }
    (request,) = fake_api.requests
    assert request.method == "GET"
    assert request.url.split("?")[0].endswith("/bookmarks/123/highlights")


async def test_highlights_missing_note_is_null(fake_api: FakeAPI) -> None:
    item = highlight(1, "passage")
    del item["note"]
    fake_api.respond_json({"highlights": [item]})

    result = await call_tool("get_article_highlights", {"article_id": 123})

    assert result["highlights"][0]["note"] is None


async def test_highlights_empty(fake_api: FakeAPI) -> None:
    fake_api.respond_json({"highlights": []})

    result = await call_tool("get_article_highlights", {"article_id": 123})

    assert result == {"article_id": 123, "total": 0, "highlights": []}


@pytest.mark.parametrize("article_id", [0, -1])
async def test_highlights_invalid_id(fake_api: FakeAPI, article_id: int) -> None:
    with pytest.raises(ToolError, match="article_id"):
        await call_tool("get_article_highlights", {"article_id": article_id})
    assert fake_api.requests == []


async def test_highlights_unauthorized(fake_api: FakeAPI, caplog: pytest.LogCaptureFixture) -> None:
    fake_api.respond_error(401)

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(ToolError) as excinfo:
            await call_tool("get_article_highlights", {"article_id": 7})

    assert str(excinfo.value) == MSG_UNAUTHORIZED
    assert TEST_TOKEN not in caplog.text


async def test_highlights_unknown_article(fake_api: FakeAPI) -> None:
    fake_api.respond_error(404, "Not found")

    with pytest.raises(ToolError) as excinfo:
        await call_tool("get_article_highlights", {"article_id": 999999})

    assert str(excinfo.value) == MSG_NOT_FOUND


async def test_highlights_server_error(fake_api: FakeAPI) -> None:
    fake_api.respond_error(500)

    with pytest.raises(ToolError) as excinfo:
        await call_tool("get_article_highlights", {"article_id": 7})

    assert str(excinfo.value) == MSG_TEMPORARY
