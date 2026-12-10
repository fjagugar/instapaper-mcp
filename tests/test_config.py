"""Tests for configuration loading and the startup check (no network)."""

import os
import subprocess
import sys
from collections.abc import Iterator

import pytest

from instapaper_mcp import server
from instapaper_mcp.config import TOKEN_ENV_VAR, ConfigError, load_token


@pytest.fixture(autouse=True)
def _clear_client_cache() -> Iterator[None]:
    server.get_client.cache_clear()
    yield
    server.get_client.cache_clear()


def test_load_token_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, "  secret-token \n")
    assert load_token() == "secret-token"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_load_token_missing_or_empty(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    if value is None:
        monkeypatch.delenv(TOKEN_ENV_VAR, raising=False)
    else:
        monkeypatch.setenv(TOKEN_ENV_VAR, value)
    with pytest.raises(ConfigError, match=TOKEN_ENV_VAR):
        load_token()


def test_get_client_is_a_single_shared_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, "secret-token")
    assert server.get_client() is server.get_client()


def test_main_without_token_exits_nonzero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(TOKEN_ENV_VAR, raising=False)
    monkeypatch.setattr(server.mcp, "run", lambda *a, **k: pytest.fail("must not start"))
    with pytest.raises(SystemExit) as excinfo:
        server.main()
    assert excinfo.value.code != 0


def test_main_with_token_runs_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, "secret-token")
    calls: list[tuple] = []
    monkeypatch.setattr(server.mcp, "run", lambda *a, **k: calls.append((a, k)))
    server.main()
    assert calls == [((), {})]


def test_startup_without_token_is_readable() -> None:
    """Running the server without a token prints a clear message, no traceback, no stdout."""
    env = {k: v for k, v in os.environ.items() if k != TOKEN_ENV_VAR}
    result = subprocess.run(
        [sys.executable, "-c", "from instapaper_mcp.server import main; main()"],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode != 0
    assert result.stdout == ""
    assert TOKEN_ENV_VAR in result.stderr
    assert "instapaper.com/developers/applications" in result.stderr
    assert "Traceback" not in result.stderr
