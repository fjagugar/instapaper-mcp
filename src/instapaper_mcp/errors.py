"""Turn Instapaper SDK errors into ``ToolError`` messages the model can act on.

Every message here is safe to show: none includes the access token. Errors are also
logged to stderr (never stdout, the MCP channel), again without the token.
"""

import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager

from fastmcp.exceptions import ToolError
from instapaper import (
    APIError,
    AuthenticationError,
    BadRequestError,
    InstapaperConnectionError,
    InstapaperError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
)

from instapaper_mcp.config import ConfigError

logger = logging.getLogger("instapaper_mcp")

MSG_UNAUTHORIZED = "Invalid or revoked Instapaper token."
MSG_FORBIDDEN = "The Instapaper application is suspended or not approved."
MSG_NOT_FOUND = "Article not found: check the article id."
MSG_RATE_LIMITED = "Instapaper rate limit reached; try again later."
MSG_TEMPORARY = "Temporary Instapaper error; try again."
MSG_BAD_REQUEST = "Invalid request: {detail}."

_MAX_DETAIL_LENGTH = 200
_BEARER_RE = re.compile(r"Bearer\s+\S+", re.IGNORECASE)


def _safe_detail(message: str) -> str:
    """Return the API's error message, trimmed and with any bearer credential redacted."""
    detail = _BEARER_RE.sub("Bearer [redacted]", message).strip().rstrip(".")
    if len(detail) > _MAX_DETAIL_LENGTH:
        detail = detail[: _MAX_DETAIL_LENGTH - 1] + "…"
    return detail or "invalid argument"


def to_tool_error(exc: InstapaperError | ConfigError, not_found: str | None = None) -> ToolError:
    """Map an SDK (or configuration) error to a ``ToolError`` with a useful message.

    Classification uses the exception type and HTTP status, never the server's message
    text, which may change.

    Args:
        exc: The error to map.
        not_found: Message for a 404, for calls where it has a clear meaning (e.g. an
            unknown article id). Without it a 404 is reported like any other status.
    """
    if isinstance(exc, ConfigError):
        return ToolError(str(exc))
    if isinstance(exc, AuthenticationError):
        return ToolError(MSG_UNAUTHORIZED)
    if isinstance(exc, PermissionDeniedError):
        return ToolError(MSG_FORBIDDEN)
    if isinstance(exc, NotFoundError) and not_found:
        return ToolError(not_found)
    if isinstance(exc, RateLimitError):
        return ToolError(MSG_RATE_LIMITED)
    if isinstance(exc, BadRequestError):
        return ToolError(MSG_BAD_REQUEST.format(detail=_safe_detail(exc.message)))
    if isinstance(exc, ServerError | InstapaperConnectionError):
        return ToolError(MSG_TEMPORARY)
    if isinstance(exc, APIError):
        # Other statuses (402 quota, 404, unexpected bodies): report status, safe detail.
        return ToolError(
            f"Instapaper returned an error (HTTP {exc.status}): {_safe_detail(exc.message)}."
        )
    return ToolError(MSG_TEMPORARY)


@contextmanager
def instapaper_errors(action: str, not_found: str | None = None) -> Iterator[None]:
    """Run an Instapaper call, re-raising its errors as ``ToolError``.

    Args:
        action: Short description of the call, for the log line (e.g. ``"list bookmarks"``).
        not_found: Message to use when the API answers 404 (see ``to_tool_error``).

    Raises:
        ToolError: for any ``InstapaperError`` or ``ConfigError`` raised inside the block.
    """
    try:
        yield
    except (InstapaperError, ConfigError) as exc:
        status = getattr(exc, "status", None)
        logger.error(
            "Instapaper %s failed: %s (status=%s): %s",
            action,
            type(exc).__name__,
            status,
            _safe_detail(str(exc)),
        )
        raise to_tool_error(exc, not_found) from exc
