"""Configuration: read the Instapaper access token from the environment.

The token is a secret: it must never be logged, included in error messages or committed.
"""

import os

TOKEN_ENV_VAR = "INSTAPAPER_ACCESS_TOKEN"
TOKEN_HELP_URL = "https://www.instapaper.com/developers/applications"


class ConfigError(Exception):
    """Raised when the server configuration is missing or invalid.

    Its message is safe to show to the user: it never contains the token.
    """


def load_token() -> str:
    """Return the Instapaper access token from ``INSTAPAPER_ACCESS_TOKEN``.

    Surrounding whitespace is stripped.

    Raises:
        ConfigError: if the variable is unset, empty or only whitespace.
    """
    token = os.environ.get(TOKEN_ENV_VAR, "").strip()
    if not token:
        raise ConfigError(
            f"{TOKEN_ENV_VAR} is not set; generate a token at {TOKEN_HELP_URL} "
            "and set it as an environment variable (or in .env)."
        )
    return token
