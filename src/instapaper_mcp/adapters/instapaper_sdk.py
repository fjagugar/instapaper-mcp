"""``ReadingListPort`` implemented with the official Instapaper SDK (``instapaper-api``).

This is the only module that knows about the SDK: it maps SDK models to domain models
and SDK exceptions to domain errors. Error messages and log lines never include the
access token. Logs go to stderr (never stdout, the MCP channel).
"""

import logging
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager

from instapaper import (
    APIError,
    AuthenticationError,
    Bookmark,
    Instapaper,
    InstapaperConnectionError,
    InstapaperError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ServerError,
)
from instapaper import BadRequestError as SDKBadRequestError
from instapaper import Highlight as SDKHighlight

from instapaper_mcp.config import ConfigError
from instapaper_mcp.domain.errors import (
    ArticleNotFoundError,
    BadRequestError,
    DomainError,
    ForbiddenError,
    RateLimitedError,
    TemporaryBackendError,
    UnauthorizedError,
    UpstreamError,
)
from instapaper_mcp.domain.models import Article, ArticleList, ArticlePage, Highlight

logger = logging.getLogger("instapaper_mcp")

_MAX_DETAIL_LENGTH = 200
_BEARER_RE = re.compile(r"Bearer\s+\S+", re.IGNORECASE)

# The API's ``section`` for each list; ``None`` means its default (``home``), and is
# not sent at all.
_SECTIONS: dict[ArticleList, str | None] = {
    ArticleList.UNREAD: None,
    ArticleList.ARCHIVE: "archive",
}


def safe_detail(message: str) -> str:
    """Return the API's error message, trimmed and with any bearer credential redacted."""
    detail = _BEARER_RE.sub("Bearer [redacted]", message).strip().rstrip(".")
    if len(detail) > _MAX_DETAIL_LENGTH:
        detail = detail[: _MAX_DETAIL_LENGTH - 1] + "…"
    return detail or "invalid argument"


def to_domain_error(exc: InstapaperError, article_specific: bool = False) -> DomainError:
    """Map an SDK error to the matching domain error.

    Classification uses the exception type and HTTP status, never the server's message
    text, which may change.

    Args:
        exc: The SDK error.
        article_specific: Whether the call targeted one article id. Only then is a 404
            reported as ``ArticleNotFoundError``; otherwise it is an ``UpstreamError``.
    """
    if isinstance(exc, AuthenticationError):
        return UnauthorizedError()
    if isinstance(exc, PermissionDeniedError):
        return ForbiddenError()
    if isinstance(exc, NotFoundError) and article_specific:
        return ArticleNotFoundError()
    if isinstance(exc, RateLimitError):
        return RateLimitedError()
    if isinstance(exc, SDKBadRequestError):
        return BadRequestError(safe_detail(exc.message))
    if isinstance(exc, ServerError | InstapaperConnectionError):
        return TemporaryBackendError()
    if isinstance(exc, APIError):
        # Other statuses (402 quota, 404, unexpected bodies): report status, safe detail.
        return UpstreamError(exc.status, safe_detail(exc.message))
    return TemporaryBackendError()


def to_article(bookmark: Bookmark) -> Article:
    """Map an SDK bookmark to a domain ``Article``."""
    return Article(
        id=bookmark.id,
        title=bookmark.title,
        url=bookmark.url,
        description=bookmark.description,
        progress=bookmark.progress.percentage,
        tags=tuple(tag.name for tag in bookmark.tags),
    )


def to_highlight(highlight: SDKHighlight) -> Highlight:
    """Map an SDK highlight to a domain ``Highlight`` (position and time are dropped)."""
    return Highlight(id=highlight.id, text=highlight.text, note=highlight.note)


class InstapaperSDKAdapter:
    """``ReadingListPort`` backed by an ``instapaper.Instapaper`` client.

    Args:
        client: The SDK client, or a zero-argument callable returning it. With a
            callable the client is only fetched when a call is made, so loading the
            token stays lazy; a ``ConfigError`` it raises is logged and propagated.
    """

    def __init__(self, client: Instapaper | Callable[[], Instapaper]) -> None:
        if isinstance(client, Instapaper):
            self._get_client: Callable[[], Instapaper] = lambda: client
        else:
            self._get_client = client

    def list_articles(self, article_list: ArticleList, limit: int, offset: int) -> ArticlePage:
        with _errors("list bookmarks"):
            page = self._get_client().bookmarks.list(
                section=_SECTIONS[article_list], limit=limit, offset=offset
            )
        return ArticlePage(
            total=page.total,
            articles=tuple(to_article(bookmark) for bookmark in page.bookmarks),
        )

    def save_article(self, url: str, title: str | None, tags: Sequence[str]) -> Article:
        with _errors("save bookmark"):
            bookmark = self._get_client().bookmarks.save(
                url, title=title or None, tags=list(tags) or None
            )
        return to_article(bookmark)

    def add_tags(self, article_id: int, tags: Sequence[str]) -> list[str]:
        with _errors("tag bookmark", article_specific=True):
            changes = self._get_client().bookmarks.update_tags(article_id, add=list(tags))
        return [tag.name for tag in changes.tags]

    def list_highlights(self, article_id: int) -> list[Highlight]:
        with _errors("list highlights", article_specific=True):
            highlights = self._get_client().highlights.list(article_id)
        return [to_highlight(highlight) for highlight in highlights]


@contextmanager
def _errors(action: str, article_specific: bool = False) -> Iterator[None]:
    """Run an SDK call, logging failures and re-raising SDK errors as domain errors.

    ``ConfigError`` (no token, raised when the client is first created) is logged and
    re-raised unchanged.

    Args:
        action: Short description of the call, for the log line (e.g. ``"list bookmarks"``).
        article_specific: See ``to_domain_error``.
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
            safe_detail(str(exc)),
        )
        if isinstance(exc, ConfigError):
            raise
        raise to_domain_error(exc, article_specific) from exc
