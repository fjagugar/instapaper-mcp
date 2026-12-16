"""Tests for tags: add_article's ``tags`` and the add_tags_to_article tool (no network)."""

import logging
from typing import Any

import pytest
from fastmcp.exceptions import ToolError
from instapaper import HTTPRequest, HTTPResponse

from instapaper_mcp.domain import validation
from instapaper_mcp.domain.errors import MSG_NOT_FOUND, MSG_UNAUTHORIZED
from tests.conftest import TEST_TOKEN, FakeAPI, call_tool, json_response

pytestmark = pytest.mark.anyio


def tag(tag_id: int, name: str) -> dict[str, Any]:
    """Build an API tag object."""
    return {"id": tag_id, "name": name, "slug": name, "count": 1}


@pytest.fixture
def save_api(fake_api: FakeAPI) -> FakeAPI:
    """Make the fake API behave like ``POST /bookmarks``, echoing the tags it receives."""

    def handler(request: HTTPRequest) -> HTTPResponse:
        body = request.json()
        tags = [tag(index + 1, item["name"]) for index, item in enumerate(body.get("tags", []))]
        return json_response(
            {
                "id": 100,
                "url": body["url"],
                "title": body.get("title"),
                "description": None,
                "progress": {"percentage": 0.0, "timestamp": 0},
                "time": 1700000000,
                "tags": tags,
            }
        )

    fake_api.handler = handler
    return fake_api


# add_article with tags


async def test_add_with_tags(save_api: FakeAPI) -> None:
    result = await call_tool(
        "add_article", {"url": "https://example.com/a", "tags": ["python", "ai"]}
    )

    assert result["tags"] == ["python", "ai"]
    (request,) = save_api.requests
    assert request.method == "POST"
    assert request.url.endswith("/bookmarks")
    assert request.json() == {
        "url": "https://example.com/a",
        "tags": [{"name": "python"}, {"name": "ai"}],
    }


@pytest.mark.parametrize("arguments", [{}, {"tags": None}, {"tags": []}, {"tags": ["", "  "]}])
async def test_add_without_tags_sends_no_tags(save_api: FakeAPI, arguments: dict) -> None:
    result = await call_tool("add_article", {"url": "https://example.com/a", **arguments})

    assert result["tags"] == []
    assert "tags" not in save_api.requests[0].json()


async def test_add_normalizes_tag_names(save_api: FakeAPI) -> None:
    result = await call_tool(
        "add_article",
        {"url": "https://example.com/a", "tags": [" python ", "", "ai", "python", "  ", "ai "]},
    )

    assert result["tags"] == ["python", "ai"]
    assert save_api.requests[0].json()["tags"] == [{"name": "python"}, {"name": "ai"}]


# add_tags_to_article


@pytest.fixture
def tag_api(fake_api: FakeAPI) -> FakeAPI:
    """Make the fake API behave like ``POST /bookmarks/{id}/tags``.

    The article already has the tag ``reading``; any other name is created.
    """

    def handler(request: HTTPRequest) -> HTTPResponse:
        added = [item["name"] for item in request.json()["add_tags"]]
        created = [tag(10 + index, name) for index, name in enumerate(added) if name != "reading"]
        return json_response(
            {"tags": [tag(1, "reading"), *created], "created_tags": created},
        )

    fake_api.handler = handler
    return fake_api


async def test_add_tags_happy_path(tag_api: FakeAPI) -> None:
    result = await call_tool(
        "add_tags_to_article", {"article_id": 123, "tags": ["reading", "to-review"]}
    )

    assert result == {
        "article_id": 123,
        "tags": ["reading", "to-review"],
    }
    (request,) = tag_api.requests
    assert request.method == "POST"
    assert request.url.endswith("/bookmarks/123/tags")
    assert request.json() == {"add_tags": [{"name": "reading"}, {"name": "to-review"}]}


async def test_add_tags_ignores_api_created_tags(fake_api: FakeAPI) -> None:
    """The real API lists every added tag in ``created_tags``, even existing ones."""
    existing = [tag(1, "reading"), tag(2, "python")]
    fake_api.handler = lambda request: json_response(
        {"tags": [*existing, tag(3, "ai")], "created_tags": existing},
    )

    result = await call_tool(
        "add_tags_to_article", {"article_id": 5, "tags": ["reading", "python"]}
    )

    assert result == {"article_id": 5, "tags": ["reading", "python", "ai"]}


async def test_add_tags_normalizes_names(tag_api: FakeAPI) -> None:
    await call_tool("add_tags_to_article", {"article_id": 7, "tags": [" a ", "a", "", "b"]})

    assert tag_api.requests[0].json() == {"add_tags": [{"name": "a"}, {"name": "b"}]}


@pytest.mark.parametrize("tags", [[], [""], ["  ", "\n"]])
async def test_add_tags_requires_a_name(tag_api: FakeAPI, tags: list[str]) -> None:
    with pytest.raises(ToolError, match="tags"):
        await call_tool("add_tags_to_article", {"article_id": 7, "tags": tags})
    assert tag_api.requests == []


@pytest.mark.parametrize("article_id", [0, -1])
async def test_add_tags_invalid_id(tag_api: FakeAPI, article_id: int) -> None:
    with pytest.raises(ToolError, match="article_id"):
        await call_tool("add_tags_to_article", {"article_id": article_id, "tags": ["x"]})
    assert tag_api.requests == []


async def test_add_tags_unauthorized(fake_api: FakeAPI, caplog: pytest.LogCaptureFixture) -> None:
    fake_api.respond_error(401)

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(ToolError) as excinfo:
            await call_tool("add_tags_to_article", {"article_id": 7, "tags": ["x"]})

    assert str(excinfo.value) == MSG_UNAUTHORIZED
    assert TEST_TOKEN not in caplog.text


async def test_add_tags_unknown_article(fake_api: FakeAPI) -> None:
    fake_api.respond_error(404, "Not found")

    with pytest.raises(ToolError) as excinfo:
        await call_tool("add_tags_to_article", {"article_id": 999999, "tags": ["x"]})

    assert str(excinfo.value) == MSG_NOT_FOUND


async def test_not_found_message_is_only_for_tagging(fake_api: FakeAPI) -> None:
    """A 404 from a call that has no article id keeps the generic message."""
    fake_api.respond_error(404, "Not found")

    with pytest.raises(ToolError) as excinfo:
        await call_tool("list_unread_articles")

    assert str(excinfo.value) != MSG_NOT_FOUND
    assert "HTTP 404" in str(excinfo.value)


# listing


async def test_listing_returns_tags(fake_api: FakeAPI) -> None:
    fake_api.respond_json(
        {
            "total": 2,
            "bookmarks": [
                {"id": 1, "tags": [tag(5, "python"), tag(6, "ai")]},
                {"id": 2},
            ],
        }
    )

    for tool in ("list_unread_articles", "list_archived_articles"):
        result = await call_tool(tool)
        assert [article["tags"] for article in result["articles"]] == [["python", "ai"], []]


# length limits

TOO_LONG_TAG = "x" * (validation.MAX_TAG_LENGTH + 1)
TOO_MANY_TAGS = [f"tag{index}" for index in range(validation.MAX_TAGS + 1)]


@pytest.mark.parametrize("tags", [[TOO_LONG_TAG], TOO_MANY_TAGS], ids=["long", "many"])
async def test_add_article_rejects_tag_limits(save_api: FakeAPI, tags: list[str]) -> None:
    with pytest.raises(ToolError, match="at most"):
        await call_tool("add_article", {"url": "https://example.com/a", "tags": tags})
    assert save_api.requests == []


@pytest.mark.parametrize("tags", [[TOO_LONG_TAG], TOO_MANY_TAGS], ids=["long", "many"])
async def test_add_tags_rejects_tag_limits(tag_api: FakeAPI, tags: list[str]) -> None:
    with pytest.raises(ToolError, match="at most"):
        await call_tool("add_tags_to_article", {"article_id": 7, "tags": tags})
    assert tag_api.requests == []


async def test_tag_limits_count_after_normalizing(tag_api: FakeAPI) -> None:
    """Padding and duplicates don't count towards the limits."""
    tags = [f"  {'x' * validation.MAX_TAG_LENGTH}  "] + ["dup"] * (validation.MAX_TAGS + 5)

    await call_tool("add_tags_to_article", {"article_id": 7, "tags": tags})

    assert len(tag_api.requests[0].json()["add_tags"]) == 2
