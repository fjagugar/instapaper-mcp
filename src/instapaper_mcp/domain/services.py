"""Use cases: validate the input, call the reading-list port, return domain models."""

from collections.abc import Iterable

from instapaper_mcp.domain import validation
from instapaper_mcp.domain.errors import InvalidInputError
from instapaper_mcp.domain.models import Article, ArticleList, ArticlePage, Highlight
from instapaper_mcp.ports.reading_list import ReadingListPort


class ReadingListService:
    """The reading-list use cases, on top of any ``ReadingListPort`` implementation.

    Every method validates its arguments first and raises ``InvalidInputError`` (before
    any backend call) when they are wrong; backend failures propagate as the port's
    ``DomainError`` subclasses.
    """

    def __init__(self, reading_list: ReadingListPort) -> None:
        self._reading_list = reading_list

    def list_unread(self, limit: int, offset: int) -> ArticlePage:
        """Return one page of the unread list."""
        return self._list(ArticleList.UNREAD, limit, offset)

    def list_archived(self, limit: int, offset: int) -> ArticlePage:
        """Return one page of the archive."""
        return self._list(ArticleList.ARCHIVE, limit, offset)

    def save_article(
        self, url: str, title: str | None = None, tags: Iterable[str] | None = None
    ) -> Article:
        """Save ``url`` (stripped, http/https only), with an optional title and tags."""
        url = validation.normalize_url(url)
        title = validation.normalize_title(title)
        tag_names = validation.normalize_tag_names(tags)
        return self._reading_list.save_article(url, title, tag_names)

    def add_tags(self, article_id: int, tags: Iterable[str]) -> list[str]:
        """Add tags to an article; return all its tag names after the change."""
        validation.check_article_id(article_id)
        tag_names = validation.normalize_tag_names(tags)
        if not tag_names:
            raise InvalidInputError("tags must contain at least one non-empty tag name.")
        return self._reading_list.add_tags(article_id, tag_names)

    def get_highlights(self, article_id: int) -> list[Highlight]:
        """Return the highlights the user made on an article."""
        validation.check_article_id(article_id)
        return self._reading_list.list_highlights(article_id)

    def _list(self, article_list: ArticleList, limit: int, offset: int) -> ArticlePage:
        validation.check_page(limit, offset)
        return self._reading_list.list_articles(article_list, limit, offset)
