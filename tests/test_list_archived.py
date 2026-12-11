"""Tests for the list_archived_articles tool, through FastMCP's in-memory client (no network)."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastmcp.exceptions import ToolError

from tests.conftest import TEST_TOKEN, FakeAPI, call_tool

pytestmark = pytest.mark.anyio

EMPTY_PAGE = {"total": 0, "bookmarks": []}


async def test_happy_path(fake_api: FakeAPI) -> None:
    fake_api.respond_json(
        {
            "total": 3,
            "bookmarks": [
                {
                    "id": 11,
                    "url": "https://example.com/read",
                    "title": "Read",
                    "description": "Worth keeping",
                    "progress": {"percentage": 1.0, "timestamp": 1},
                    "time": 1700000000,
                    "liked": True,
                },
            ],
        }
    )

    result = await call_tool("list_archived_articles", {"limit": 1, "offset": 2})

    assert result == {
        "total": 3,
        "articles": [
            {
                "id": 11,
                "title": "Read",
                "url": "https://example.com/read",
                "description": "Worth keeping",
                "progress": 1.0,
                "tags": [],
            }
        ],
    }
    (request,) = fake_api.requests
    url = urlparse(request.url)
    assert request.method == "GET"
    assert url.path.endswith("/bookmarks")
    query = parse_qs(url.query)
    assert query["section"] == ["archive"]
    assert query["limit"] == ["1"]
    assert query["offset"] == ["2"]


async def test_defaults(fake_api: FakeAPI) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    await call_tool("list_archived_articles")

    query = parse_qs(urlparse(fake_api.requests[0].url).query)
    assert query["section"] == ["archive"]
    assert query.get("limit", ["25"]) == ["25"]
    assert query.get("offset", ["0"]) == ["0"]


async def test_unread_does_not_ask_for_archive(fake_api: FakeAPI) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    await call_tool("list_unread_articles")

    query = parse_qs(urlparse(fake_api.requests[0].url).query)
    assert query.get("section", ["home"]) == ["home"]


async def test_empty_list(fake_api: FakeAPI) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    assert await call_tool("list_archived_articles") == {"total": 0, "articles": []}


async def test_null_fields(fake_api: FakeAPI) -> None:
    fake_api.respond_json(
        {
            "total": 1,
            "bookmarks": [
                {"id": 7, "url": None, "title": None, "description": None, "progress": None}
            ],
        }
    )

    result = await call_tool("list_archived_articles")

    assert result["articles"] == [
        {"id": 7, "title": None, "url": None, "description": None, "progress": 0.0, "tags": []}
    ]


@pytest.mark.parametrize(
    ("arguments", "match"),
    [({"limit": 0}, "limit"), ({"limit": 501}, "limit"), ({"offset": -1}, "offset")],
)
async def test_out_of_range_arguments(fake_api: FakeAPI, arguments: dict, match: str) -> None:
    fake_api.respond_json(EMPTY_PAGE)

    with pytest.raises(ToolError, match=match):
        await call_tool("list_archived_articles", arguments)
    assert fake_api.requests == []


async def test_invalid_token(fake_api: FakeAPI) -> None:
    fake_api.respond_error(401, "Invalid token")

    with pytest.raises(ToolError) as excinfo:
        await call_tool("list_archived_articles")

    assert str(excinfo.value) == "Invalid or revoked Instapaper token."
    assert TEST_TOKEN not in str(excinfo.value)
