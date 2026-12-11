"""Tests for the list_unread_articles tool, through FastMCP's in-memory client (no network)."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastmcp.exceptions import ToolError

from tests.conftest import FakeAPI, call_tool

pytestmark = pytest.mark.anyio

EMPTY_PAGE = {"total": 0, "bookmarks": []}


async def test_happy_path(fake_api: FakeAPI) -> None:
    fake_api.respond_json(
        {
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
                    "tags": [
                        {"id": 5, "name": "python", "slug": "python", "count": 3},
                        {"id": 6, "name": "ai", "slug": "ai", "count": 1},
                    ],
                },
                {
                    "id": 2,
                    "url": "https://example.com/b",
                    "title": "B",
                    "description": "",
                    "progress": {"percentage": 1.0, "timestamp": 2},
                    "time": 1700000001,
                },
            ],
        }
    )

    result = await call_tool("list_unread_articles", {"limit": 10, "offset": 20})

    assert result == {
        "total": 42,
        "articles": [
            {
                "id": 1,
                "title": "A",
                "url": "https://example.com/a",
                "description": "About A",
                "progress": 0.3,
                "tags": ["python", "ai"],
            },
            {
                "id": 2,
                "title": "B",
                "url": "https://example.com/b",
                "description": "",
                "progress": 1.0,
                "tags": [],
            },
        ],
    }
    (request,) = fake_api.requests
    url = urlparse(request.url)
    assert request.method == "GET"
    assert url.path.endswith("/bookmarks")
    query = parse_qs(url.query)
    assert query["limit"] == ["10"]
    assert query["offset"] == ["20"]
    assert "section" not in query


async def test_defaults(fake_api: FakeAPI) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    await call_tool("list_unread_articles")

    query = parse_qs(urlparse(fake_api.requests[0].url).query)
    assert query.get("limit", ["25"]) == ["25"]
    assert query.get("offset", ["0"]) == ["0"]


async def test_empty_list(fake_api: FakeAPI) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    assert await call_tool("list_unread_articles") == {"total": 0, "articles": []}


async def test_null_fields(fake_api: FakeAPI) -> None:
    fake_api.respond_json(
        {
            "total": 1,
            "bookmarks": [
                {"id": 7, "url": None, "title": None, "description": None, "progress": None}
            ],
        }
    )

    result = await call_tool("list_unread_articles")

    assert result["articles"] == [
        {"id": 7, "title": None, "url": None, "description": None, "progress": 0.0, "tags": []}
    ]


async def test_missing_fields(fake_api: FakeAPI) -> None:
    fake_api.respond_json({"total": 1, "bookmarks": [{"id": 8}]})

    result = await call_tool("list_unread_articles")

    assert result["articles"] == [
        {"id": 8, "title": None, "url": None, "description": None, "progress": 0.0, "tags": []}
    ]


@pytest.mark.parametrize("limit", [1, 500])
async def test_limit_bounds_are_accepted(fake_api: FakeAPI, limit: int) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    await call_tool("list_unread_articles", {"limit": limit})

    assert parse_qs(urlparse(fake_api.requests[0].url).query)["limit"] == [str(limit)]


@pytest.mark.parametrize(
    ("arguments", "match"),
    [({"limit": 0}, "limit"), ({"limit": 501}, "limit"), ({"offset": -1}, "offset")],
)
async def test_out_of_range_arguments(fake_api: FakeAPI, arguments: dict, match: str) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    with pytest.raises(ToolError, match=match):
        await call_tool("list_unread_articles", arguments)
    assert fake_api.requests == []
