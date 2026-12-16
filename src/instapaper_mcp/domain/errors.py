"""Domain errors. Every message is safe to show to the user (it never holds the token).

Adapters translate their library's failures into these; the exposed API turns them into
its own error type (``ToolError`` for MCP) using ``str(exc)`` as the message.
"""

MSG_UNAUTHORIZED = "Invalid or revoked Instapaper token."
MSG_FORBIDDEN = "The Instapaper application is suspended or not approved."
MSG_NOT_FOUND = "Article not found: check the article id."
MSG_RATE_LIMITED = "Instapaper rate limit reached; try again later."
MSG_TEMPORARY = "Temporary Instapaper error; try again."
MSG_BAD_REQUEST = "Invalid request: {detail}."
MSG_UPSTREAM = "Instapaper returned an error (HTTP {status}): {detail}."


class DomainError(Exception):
    """Base class for every error the domain reports. ``str(exc)`` is user-facing."""


class InvalidInputError(DomainError):
    """An argument failed validation; nothing was sent to the backend."""


class ArticleNotFoundError(DomainError):
    """The article id given does not exist in the reading list."""

    def __init__(self, message: str = MSG_NOT_FOUND) -> None:
        super().__init__(message)


class BackendError(DomainError):
    """The reading-list backend failed to complete the request."""


class UnauthorizedError(BackendError):
    """The credentials are invalid or were revoked."""

    def __init__(self, message: str = MSG_UNAUTHORIZED) -> None:
        super().__init__(message)


class ForbiddenError(BackendError):
    """The application is not allowed to use the backend."""

    def __init__(self, message: str = MSG_FORBIDDEN) -> None:
        super().__init__(message)


class RateLimitedError(BackendError):
    """Too many requests: retry later."""

    def __init__(self, message: str = MSG_RATE_LIMITED) -> None:
        super().__init__(message)


class TemporaryBackendError(BackendError):
    """A transient failure (server error, network problem): retrying may work."""

    def __init__(self, message: str = MSG_TEMPORARY) -> None:
        super().__init__(message)


class BadRequestError(BackendError):
    """The backend rejected the request; ``detail`` is its (already sanitized) reason."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(MSG_BAD_REQUEST.format(detail=detail))


class UpstreamError(BackendError):
    """Any other backend error, with its HTTP ``status`` and sanitized ``detail``."""

    def __init__(self, status: int | None, detail: str) -> None:
        self.status = status
        self.detail = detail
        super().__init__(MSG_UPSTREAM.format(status=status, detail=detail))
