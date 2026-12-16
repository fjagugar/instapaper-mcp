"""The port the domain uses to reach a reading-list backend (e.g. Instapaper)."""

from collections.abc import Sequence
from typing import Protocol

from instapaper_mcp.domain.models import Article, ArticleList, ArticlePage, Highlight


class ReadingListPort(Protocol):
    """What the use cases need from a reading-list backend.

    Callers pass already validated and normalized arguments (see
    ``instapaper_mcp.domain.validation``); implementations need not check them again.

    Error contract: every backend failure is raised as a
    ``instapaper_mcp.domain.errors.DomainError`` subclass with a safe, user-facing
    message (never containing credentials):

    - ``UnauthorizedError``: invalid or revoked credentials.
    - ``ForbiddenError``: the application may not use the backend.
    - ``RateLimitedError``: too many requests.
    - ``TemporaryBackendError``: server or network failure; retrying may work.
    - ``BadRequestError``: the backend rejected the arguments (with a detail).
    - ``UpstreamError``: any other backend error (with status and detail).
    - ``ArticleNotFoundError``: only from the calls that take an ``article_id``
      (``add_tags`` and ``list_highlights``) when that article does not exist.

    Implementations that load their configuration lazily may also raise
    ``instapaper_mcp.config.ConfigError`` when it is missing.
    """

    def list_articles(self, article_list: ArticleList, limit: int, offset: int) -> ArticlePage:
        """Return one page of ``article_list``: at most ``limit`` articles after ``offset``."""
        ...

    def save_article(self, url: str, title: str | None, tags: Sequence[str]) -> Article:
        """Save ``url`` to the unread list (updating it if already saved) and return it.

        ``title`` ``None`` lets the backend find the title; ``tags`` may be empty.
        """
        ...

    def add_tags(self, article_id: int, tags: Sequence[str]) -> list[str]:
        """Add ``tags`` (non-empty) to the article; return all its tag names afterwards."""
        ...

    def list_highlights(self, article_id: int) -> list[Highlight]:
        """Return the article's highlights, in the backend's order."""
        ...
