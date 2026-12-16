"""Domain models: plain, immutable values with no dependency on any library."""

from dataclasses import dataclass
from enum import StrEnum


class ArticleList(StrEnum):
    """The reading lists an article can be listed from."""

    UNREAD = "unread"
    ARCHIVE = "archive"


@dataclass(frozen=True)
class Article:
    """An article saved in the reading list.

    ``title``, ``url`` and ``description`` may be ``None``; ``progress`` is the fraction
    already read, from 0.0 (not started) to 1.0 (finished); ``tags`` holds the article's
    tag names (empty when it has none).
    """

    id: int
    title: str | None
    url: str | None
    description: str | None
    progress: float
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class ArticlePage:
    """One page of a list: ``total`` counts the whole list, not just this page."""

    total: int
    articles: tuple[Article, ...]


@dataclass(frozen=True)
class Highlight:
    """A passage the user highlighted; ``note`` is their own comment on it, or ``None``."""

    id: int
    text: str
    note: str | None = None
