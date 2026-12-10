"""Configuration: read the Instapaper access token.

The token comes from the ``INSTAPAPER_ACCESS_TOKEN`` environment variable or, failing
that, from the system keyring (the macOS Keychain on a Mac).

The token is a secret: it must never be logged, included in error messages or committed.
"""

import logging
import os

import keyring

TOKEN_ENV_VAR = "INSTAPAPER_ACCESS_TOKEN"
TOKEN_HELP_URL = "https://www.instapaper.com/developers/applications"
KEYRING_SERVICE = "instapaper-mcp"
KEYRING_USERNAME = "token"

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Raised when the server configuration is missing or invalid.

    Its message is safe to show to the user: it never contains the token.
    """


def _token_from_keyring() -> str:
    """Return the token stored in the keyring, or ``""`` if there is none.

    A keyring failure (for example, no usable backend) is treated as "no token" and
    logged as a warning on stderr, without the token or the exception details.
    """
    try:
        token = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except Exception as exc:  # any backend failure means "no token"
        logger.warning(
            "Could not read the token from the Keychain (%s); ignoring it.", type(exc).__name__
        )
        return ""
    return (token or "").strip()


def load_token() -> str:
    """Return the Instapaper access token.

    Looks first at ``INSTAPAPER_ACCESS_TOKEN`` and, if it is unset or empty, at the
    keyring entry with service ``instapaper-mcp`` and username ``token``. Surrounding
    whitespace is stripped.

    Raises:
        ConfigError: if neither source provides a non-empty token.
    """
    token = os.environ.get(TOKEN_ENV_VAR, "").strip() or _token_from_keyring()
    if not token:
        raise ConfigError(
            f"{TOKEN_ENV_VAR} is not set; generate a token at {TOKEN_HELP_URL} "
            "and set it as an environment variable (or in .env), or store it in the macOS "
            f"Keychain (service '{KEYRING_SERVICE}', account '{KEYRING_USERNAME}')."
        )
    return token
