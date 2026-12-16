"""End-to-end tests: Instapaper API errors reach the model as the right ToolError.

The full stack runs (tools, service, SDK adapter, real SDK on a fake transport); the
adapter's mapping itself is unit-tested in ``test_adapter_instapaper_sdk.py``.
"""

import logging
from typing import Any

import pytest
from fastmcp.exceptions import ToolError
from instapaper import HTTPRequest, HTTPResponse, InstapaperConnectionError

from instapaper_mcp.domain.errors import (
    MSG_BAD_REQUEST,
    MSG_FORBIDDEN,
    MSG_RATE_LIMITED,
    MSG_TEMPORARY,
    MSG_UNAUTHORIZED,
)
from tests.conftest import TEST_TOKEN, FakeAPI, call_tool

pytestmark = pytest.mark.anyio

TOOLS = [
    ("list_unread_articles", {}),
    ("add_article", {"url": "https://example.com"}),
    ("add_tags_to_article", {"article_id": 1, "tags": ["x"]}),
]


@pytest.mark.parametrize(("tool", "arguments"), TOOLS)
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, MSG_UNAUTHORIZED),
        (403, MSG_FORBIDDEN),
        (429, MSG_RATE_LIMITED),
        (500, MSG_TEMPORARY),
        (503, MSG_TEMPORARY),
    ],
)
async def test_status_messages(
    fake_api: FakeAPI,
    caplog: pytest.LogCaptureFixture,
    tool: str,
    arguments: dict[str, Any],
    status: int,
    expected: str,
) -> None:
    fake_api.respond_error(status)

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(ToolError) as excinfo:
            await call_tool(tool, arguments)

    assert str(excinfo.value) == expected
    assert f"status={status}" in caplog.text
    assert TEST_TOKEN not in caplog.text


async def test_status_decides_not_message(fake_api: FakeAPI) -> None:
    """The message text from the API is not used to classify the error."""
    fake_api.respond_error(401, "Rate limit exceeded")

    with pytest.raises(ToolError) as excinfo:
        await call_tool("list_unread_articles")

    assert str(excinfo.value) == MSG_UNAUTHORIZED


@pytest.mark.parametrize(("tool", "arguments"), TOOLS)
async def test_bad_request_includes_detail(
    fake_api: FakeAPI, tool: str, arguments: dict[str, Any]
) -> None:
    fake_api.respond_error(400, "Invalid url")

    with pytest.raises(ToolError) as excinfo:
        await call_tool(tool, arguments)

    assert str(excinfo.value) == MSG_BAD_REQUEST.format(detail="Invalid url")


async def test_bad_request_redacts_bearer(
    fake_api: FakeAPI, caplog: pytest.LogCaptureFixture
) -> None:
    fake_api.respond_error(400, f"bad header Bearer {TEST_TOKEN}")

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(ToolError) as excinfo:
            await call_tool("list_unread_articles")

    assert TEST_TOKEN not in str(excinfo.value)
    assert TEST_TOKEN not in caplog.text


async def test_network_error(fake_api: FakeAPI) -> None:
    def unreachable(request: HTTPRequest) -> HTTPResponse:
        raise InstapaperConnectionError("Could not reach Instapaper: timed out")

    fake_api.handler = unreachable

    with pytest.raises(ToolError) as excinfo:
        await call_tool("list_unread_articles")

    assert str(excinfo.value) == MSG_TEMPORARY


@pytest.mark.parametrize(("tool", "arguments"), TOOLS)
async def test_missing_token_at_call_time(tool: str, arguments: dict[str, Any]) -> None:
    """Without a token (and no fake client) the tool fails cleanly, without network."""
    with pytest.raises(ToolError, match="INSTAPAPER_ACCESS_TOKEN"):
        await call_tool(tool, arguments)


@pytest.mark.parametrize(
    ("tool", "arguments", "match"),
    [
        ("list_unread_articles", {"limit": 0}, "limit"),
        ("add_article", {"url": "example.com"}, "http"),
        ("add_tags_to_article", {"article_id": 0, "tags": ["x"]}, "article_id"),
        ("get_article_highlights", {"article_id": -1}, "article_id"),
    ],
)
async def test_invalid_input_reported_before_missing_token(
    tool: str, arguments: dict[str, Any], match: str
) -> None:
    """Arguments are validated before the token is loaded, as they always were."""
    with pytest.raises(ToolError, match=match):
        await call_tool(tool, arguments)


@pytest.mark.parametrize(("tool", "arguments"), TOOLS)
async def test_tools_write_nothing_to_stdout(
    fake_api: FakeAPI, capfd: pytest.CaptureFixture[str], tool: str, arguments: dict[str, Any]
) -> None:
    """stdout is the MCP channel: neither success nor failure may write to it."""
    fake_api.respond_error(500)

    with pytest.raises(ToolError):
        await call_tool(tool, arguments)

    assert capfd.readouterr().out == ""
