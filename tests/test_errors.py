"""Tests for the mapping of Instapaper errors to ToolError (fake transport, no network)."""

import json
import logging
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from instapaper import HTTPRequest, HTTPResponse, Instapaper, InstapaperConnectionError

from instapaper_mcp import server

pytestmark = pytest.mark.anyio

TOKEN = "secret-test-token-123"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def use_status(monkeypatch: pytest.MonkeyPatch, status: int, message: str = "boom") -> None:
    """Make every API call answer with ``status`` and the standard error body."""

    def transport(request: HTTPRequest) -> HTTPResponse:
        body = {"error": {"code": status, "message": message}}
        return HTTPResponse(status=status, body=json.dumps(body).encode())

    client = Instapaper(TOKEN, transport=transport)
    monkeypatch.setattr(server, "get_client", lambda: client)


async def call(tool: str, arguments: dict[str, Any]) -> Any:
    async with Client(server.mcp) as client:
        return await client.call_tool(tool, arguments)


TOOLS = [
    ("list_unread_articles", {}),
    ("add_article", {"url": "https://example.com"}),
]


@pytest.mark.parametrize(("tool", "arguments"), TOOLS)
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "Invalid or revoked Instapaper token."),
        (403, "The Instapaper application is suspended or not approved."),
        (429, "Instapaper rate limit reached; try again later."),
        (500, "Temporary Instapaper error; try again."),
        (503, "Temporary Instapaper error; try again."),
    ],
)
async def test_status_messages(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tool: str,
    arguments: dict[str, Any],
    status: int,
    expected: str,
) -> None:
    use_status(monkeypatch, status)

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(ToolError) as excinfo:
            await call(tool, arguments)

    assert str(excinfo.value) == expected
    assert f"status={status}" in caplog.text
    assert TOKEN not in caplog.text


async def test_bad_request_includes_detail(monkeypatch: pytest.MonkeyPatch) -> None:
    use_status(monkeypatch, 400, "Invalid url")

    with pytest.raises(ToolError) as excinfo:
        await call("add_article", {"url": "https://example.com"})

    assert str(excinfo.value) == "Invalid request: Invalid url."


async def test_bad_request_redacts_bearer(monkeypatch: pytest.MonkeyPatch) -> None:
    use_status(monkeypatch, 400, f"bad header Bearer {TOKEN}")

    with pytest.raises(ToolError) as excinfo:
        await call("list_unread_articles", {})

    assert TOKEN not in str(excinfo.value)


async def test_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def transport(request: HTTPRequest) -> HTTPResponse:
        raise InstapaperConnectionError("Could not reach Instapaper: timed out")

    client = Instapaper(TOKEN, transport=transport)
    monkeypatch.setattr(server, "get_client", lambda: client)

    with pytest.raises(ToolError) as excinfo:
        await call("list_unread_articles", {})

    assert str(excinfo.value) == "Temporary Instapaper error; try again."
