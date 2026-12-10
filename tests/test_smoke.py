"""Smoke tests: the package imports, and the test suite cannot reach the network."""

import pytest

from instapaper_mcp import server
from instapaper_mcp.config import TOKEN_ENV_VAR


def test_imports() -> None:
    import fastmcp  # noqa: F401
    import instapaper  # noqa: F401

    import instapaper_mcp.server  # noqa: F401


def test_network_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    """The autouse guard in conftest stops the real SDK transport from going online."""
    monkeypatch.setenv(TOKEN_ENV_VAR, "secret-test-token-123")
    with pytest.raises(Exception, match="Network access is disabled"):
        server.get_client().bookmarks.list()
