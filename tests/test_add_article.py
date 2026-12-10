"""Tests for the add_article tool, through FastMCP's in-memory client (no network)."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from instapaper import HTTPRequest, HTTPResponse, Instapaper

from instapaper_mcp import server

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def fake_client(requests: list[HTTPRequest]) -> Callable[[], Instapaper]:
    """Build a get_client replacement that behaves like POST /bookmarks.

    Saving a URL already saved returns the existing bookmark's id, as the API does.
    """
    ids: dict[str, int] = {}

    def transport(request: HTTPRequest) -> HTTPResponse:
        requests.append(request)
        body = request.json()
        bookmark_id = ids.setdefault(body["url"], len(ids) + 100)
        payload = {
            "id": bookmark_id,
            "url": body["url"],
            "title": body.get("title"),
            "description": None,
            "progress": {"percentage": 0.0, "timestamp": 0},
            "time": 1700000000,
        }
        return HTTPResponse(status=200, body=json.dumps(payload).encode())

    client = Instapaper("test-token", transport=transport)
    return lambda: client


async def call(arguments: dict[str, Any]) -> dict[str, Any]:
    async with Client(server.mcp) as client:
        result = await client.call_tool("add_article", arguments)
    return result.structured_content


async def test_add_with_title(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[HTTPRequest] = []
    monkeypatch.setattr(server, "get_client", fake_client(requests))

    result = await call({"url": "https://example.com/a", "title": "A"})

    assert result == {
        "id": 100,
        "title": "A",
        "url": "https://example.com/a",
        "description": None,
        "progress": 0.0,
    }
    (request,) = requests
    assert request.method == "POST"
    assert request.url.endswith("/bookmarks")
    assert request.json() == {"url": "https://example.com/a", "title": "A"}


async def test_add_without_title(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[HTTPRequest] = []
    monkeypatch.setattr(server, "get_client", fake_client(requests))

    result = await call({"url": "http://example.com/b"})

    assert result["title"] is None
    assert requests[0].json() == {"url": "http://example.com/b"}


async def test_same_url_twice_returns_same_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "get_client", fake_client([]))

    first = await call({"url": "https://example.com/a"})
    second = await call({"url": "https://example.com/a"})

    assert first["id"] == second["id"]


@pytest.mark.parametrize("url", ["example.com", "ftp://example.com", "", "javascript:alert(1)"])
async def test_invalid_url(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    requests: list[HTTPRequest] = []
    monkeypatch.setattr(server, "get_client", fake_client(requests))

    with pytest.raises(ToolError, match="http"):
        await call({"url": url})
    assert requests == []
