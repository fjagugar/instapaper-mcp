"""Shared fixtures: a fake Instapaper API, and guards so no test can reach the network.

The end-to-end tool tests use the real stack: the MCP tools, the domain service, the
Instapaper SDK adapter and the real ``Instapaper`` SDK client, with only its
``transport`` replaced by a fake that answers in memory. Request building and
response/error parsing are therefore exercised for real.
"""

import json
import socket
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import keyring
import pytest
from fastmcp import Client, FastMCP
from instapaper import HTTPRequest, HTTPResponse, Instapaper

from instapaper_mcp import server
from instapaper_mcp.adapters.instapaper_sdk import InstapaperSDKAdapter
from instapaper_mcp.api.tools import create_mcp_server
from instapaper_mcp.config import TOKEN_ENV_VAR
from instapaper_mcp.domain.services import ReadingListService

TEST_TOKEN = "secret-test-token-123"

_real_get_client = server.get_client

Handler = Callable[[HTTPRequest], HTTPResponse]

# The app ``call_tool`` talks to: the production one (``server.mcp``) unless the
# ``fake_api`` fixture swaps in an app wired to the fake API for the test's duration.
_app_under_test: FastMCP = server.mcp


@pytest.fixture
def anyio_backend() -> str:
    """Run the async tests (``pytest.mark.anyio``) on asyncio only."""
    return "asyncio"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any attempt to open a network connection from the test process."""

    def blocked(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("Network access is disabled in tests")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


@pytest.fixture(autouse=True)
def _isolated_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Start each test with no token (environment or keyring) and no cached client.

    The real keyring is never touched: ``keyring.get_password`` returns ``None``.
    """
    monkeypatch.delenv(TOKEN_ENV_VAR, raising=False)
    monkeypatch.setattr(keyring, "get_password", lambda service, username: None)
    _real_get_client.cache_clear()
    yield
    _real_get_client.cache_clear()


def json_response(payload: Any, status: int = 200) -> HTTPResponse:
    """Build an HTTP response with a JSON body."""
    return HTTPResponse(status=status, body=json.dumps(payload).encode())


def error_response(status: int, message: str = "boom") -> HTTPResponse:
    """Build an Instapaper error response: ``{"error": {"code", "message"}}``."""
    return json_response({"error": {"code": status, "message": message}}, status=status)


@dataclass
class FakeAPI:
    """In-memory stand-in for the Instapaper API, plugged in as the SDK's transport.

    Set ``handler`` to decide how each request is answered; every request is recorded
    in ``requests``.
    """

    handler: Handler = lambda request: error_response(500, "no handler set")  # noqa: E731
    requests: list[HTTPRequest] = field(default_factory=list)

    def transport(self, request: HTTPRequest) -> HTTPResponse:
        """Record the request and answer it with ``handler``."""
        self.requests.append(request)
        return self.handler(request)

    def respond_json(self, payload: Any, status: int = 200) -> None:
        """Answer every request with ``payload`` as JSON."""
        self.handler = lambda request: json_response(payload, status)

    def respond_error(self, status: int, message: str = "boom") -> None:
        """Answer every request with an Instapaper error of the given HTTP status."""
        self.handler = lambda request: error_response(status, message)


def build_app(api: FakeAPI) -> FastMCP:
    """Build the MCP app the way ``server.py`` does, but on an SDK client using ``api``."""
    client = Instapaper(TEST_TOKEN, transport=api.transport)
    return create_mcp_server(ReadingListService(InstapaperSDKAdapter(client)))


@pytest.fixture
def fake_api(monkeypatch: pytest.MonkeyPatch) -> FakeAPI:
    """Make ``call_tool`` use an app whose Instapaper client is backed by a ``FakeAPI``."""
    api = FakeAPI()
    monkeypatch.setattr(sys.modules[__name__], "_app_under_test", build_app(api))
    return api


async def call_tool(name: str, arguments: dict[str, Any] | None = None) -> Any:
    """Call a tool through FastMCP's in-memory client and return its structured result.

    Raises:
        ToolError: when the tool reports an error.
    """
    async with Client(_app_under_test) as client:
        result = await client.call_tool(name, arguments or {})
    return result.structured_content
