"""Tests for the list_unread_articles tool, through FastMCP's in-memory client (no network)."""

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from instapaper import HTTPRequest, HTTPResponse, Instapaper

from instapaper_mcp import server

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def fake_client(payload: dict[str, Any], requests: list[HTTPRequest]) -> Callable[[], Instapaper]:
    """Build a get_client replacement whose transport records requests and returns payload."""

    def transport(request: HTTPRequest) -> HTTPResponse:
        requests.append(request)
        return HTTPResponse(status=200, body=json.dumps(payload).encode())

    client = Instapaper("test-token", transport=transport)
    return lambda: client


async def call(arguments: dict[str, Any]) -> dict[str, Any]:
    async with Client(server.mcp) as client:
        result = await client.call_tool("list_unread_articles", arguments)
    return result.structured_content


async def test_happy_path(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[HTTPRequest] = []
    payload = {
        "total": 42,
        "bookmarks": [
            {
                "id": 1,
                "url": "https://example.com/a",
                "title": "A",
                "description": "About A",
                "progress": {"percentage": 0.3, "timestamp": 1},
                "time": 1700000000,
                "liked": True,
            }
        ],
    }
    monkeypatch.setattr(server, "get_client", fake_client(payload, requests))

    result = await call({"limit": 10, "offset": 20})

    assert result == {
        "total": 42,
        "articles": [
            {
                "id": 1,
                "title": "A",
                "url": "https://example.com/a",
                "description": "About A",
                "progress": 0.3,
            }
        ],
    }
    (request,) = requests
    url = urlparse(request.url)
    assert request.method == "GET"
    assert url.path.endswith("/bookmarks")
    query = parse_qs(url.query)
    assert query["limit"] == ["10"]
    assert query["offset"] == ["20"]
    assert "section" not in query


async def test_null_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "total": 1,
        "bookmarks": [{"id": 7, "url": None, "title": None, "description": None, "progress": None}],
    }
    monkeypatch.setattr(server, "get_client", fake_client(payload, []))

    result = await call({})

    assert result["articles"] == [
        {"id": 7, "title": None, "url": None, "description": None, "progress": 0.0}
    ]


async def test_empty_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "get_client", fake_client({"total": 0, "bookmarks": []}, []))
    assert await call({}) == {"total": 0, "articles": []}


@pytest.mark.parametrize("arguments", [{"limit": 0}, {"limit": 501}, {"offset": -1}])
async def test_invalid_arguments(monkeypatch: pytest.MonkeyPatch, arguments: dict) -> None:
    requests: list[HTTPRequest] = []
    monkeypatch.setattr(server, "get_client", fake_client({"total": 0, "bookmarks": []}, requests))

    with pytest.raises(ToolError, match="limit|offset"):
        await call(arguments)
    assert requests == []
