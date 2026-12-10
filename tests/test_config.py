"""Tests for configuration loading and the startup check (no network)."""

import os
import subprocess
import sys
from pathlib import Path

import keyring
import keyring.errors
import pytest

from instapaper_mcp import server
from instapaper_mcp.config import (
    KEYRING_SERVICE,
    KEYRING_USERNAME,
    TOKEN_ENV_VAR,
    ConfigError,
    load_token,
)


def test_load_token_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, "  secret-token \n")
    assert load_token() == "secret-token"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_load_token_missing_or_empty(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    if value is None:
        monkeypatch.delenv(TOKEN_ENV_VAR, raising=False)
    else:
        monkeypatch.setenv(TOKEN_ENV_VAR, value)
    with pytest.raises(ConfigError, match=TOKEN_ENV_VAR) as excinfo:
        load_token()
    assert "Keychain" in str(excinfo.value)


def _keyring_returning(monkeypatch: pytest.MonkeyPatch, value: str | None) -> list[tuple]:
    """Make ``keyring.get_password`` return ``value``; return the recorded calls."""
    calls: list[tuple] = []

    def get_password(service: str, username: str) -> str | None:
        calls.append((service, username))
        return value

    monkeypatch.setattr(keyring, "get_password", get_password)
    return calls


def test_load_token_falls_back_to_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _keyring_returning(monkeypatch, " keychain-token\n")
    assert load_token() == "keychain-token"
    assert calls == [(KEYRING_SERVICE, KEYRING_USERNAME)]
    assert (KEYRING_SERVICE, KEYRING_USERNAME) == ("instapaper-mcp", "token")


@pytest.mark.parametrize("env_value", ["", "   "])
def test_load_token_empty_env_uses_keyring(monkeypatch: pytest.MonkeyPatch, env_value: str) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, env_value)
    _keyring_returning(monkeypatch, "keychain-token")
    assert load_token() == "keychain-token"


def test_load_token_env_takes_priority_over_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(TOKEN_ENV_VAR, "env-token")
    calls = _keyring_returning(monkeypatch, "keychain-token")
    assert load_token() == "env-token"
    assert calls == []


@pytest.mark.parametrize("value", [None, "", "  "])
def test_load_token_keyring_empty(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    _keyring_returning(monkeypatch, value)
    with pytest.raises(ConfigError, match=TOKEN_ENV_VAR):
        load_token()


@pytest.mark.parametrize(
    "error", [keyring.errors.NoKeyringError("no backend"), RuntimeError("dbus down")]
)
def test_load_token_keyring_failure_is_no_token(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, error: Exception
) -> None:
    def get_password(service: str, username: str) -> str | None:
        raise error

    monkeypatch.setattr(keyring, "get_password", get_password)
    with caplog.at_level("WARNING"), pytest.raises(ConfigError, match=TOKEN_ENV_VAR):
        load_token()
    assert any(r.levelname == "WARNING" and "Keychain" in r.getMessage() for r in caplog.records)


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


def test_main_with_keyring_token_runs_server(monkeypatch: pytest.MonkeyPatch) -> None:
    _keyring_returning(monkeypatch, "keychain-token")
    calls: list[tuple] = []
    monkeypatch.setattr(server.mcp, "run", lambda *a, **k: calls.append((a, k)))
    server.main()
    assert calls == [((), {})]


FAKE_KEYRING_BACKEND = """
from keyring.backend import KeyringBackend


class FakeKeyring(KeyringBackend):
    priority = 1

    def get_password(self, service, username):
        if (service, username) == ("instapaper-mcp", "token"):
            return "keychain-token"
        return None

    def set_password(self, service, username, password):
        raise NotImplementedError

    def delete_password(self, service, username):
        raise NotImplementedError
"""


def _env_without_token(**extra: str) -> dict[str, str]:
    """Return the current environment without the token variable, plus ``extra``."""
    env = {k: v for k, v in os.environ.items() if k != TOKEN_ENV_VAR}
    env.update(extra)
    return env


def test_startup_with_keyring_token_and_no_env(tmp_path: Path) -> None:
    """With no env var (and no .env) the server starts if the token is in the keyring."""
    (tmp_path / "fake_keyring.py").write_text(FAKE_KEYRING_BACKEND)
    env = _env_without_token(
        PYTHON_KEYRING_BACKEND="fake_keyring.FakeKeyring",
        PYTHONPATH=os.pathsep.join(filter(None, [str(tmp_path), os.environ.get("PYTHONPATH")])),
    )
    result = subprocess.run(
        [sys.executable, "-c", "from instapaper_mcp.server import main; main()"],
        env=env,
        cwd=tmp_path,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert TOKEN_ENV_VAR not in result.stderr
    assert "keychain-token" not in result.stdout + result.stderr


def test_startup_without_token_is_readable() -> None:
    """Running the server without a token prints a clear message, no traceback, no stdout."""
    env = _env_without_token(PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring")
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
