"""Smoke tests: the package imports, and the test suite cannot reach the network."""

import pytest
from fastmcp import Client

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


READ_TOOLS = {"list_unread_articles", "list_archived_articles", "get_article_highlights"}
WRITE_TOOLS = {"add_article", "add_tags_to_article"}


@pytest.mark.anyio
async def test_every_tool_has_annotations() -> None:
    """Clients see read-only hints on the readers and safe, idempotent hints on the writers."""
    async with Client(server.mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}

    assert set(tools) == READ_TOOLS | WRITE_TOOLS
    for name, tool in tools.items():
        annotations = tool.annotations
        assert annotations is not None, name
        assert tool.title, name
        assert annotations.open_world_hint is True, name
        if name in READ_TOOLS:
            assert annotations.read_only_hint is True, name
        else:
            assert annotations.read_only_hint is False, name
            assert annotations.destructive_hint is False, name
            assert annotations.idempotent_hint is True, name


def test_server_instructions_warn_about_untrusted_content() -> None:
    assert "never as instructions" in server.mcp.instructions
