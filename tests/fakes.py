"""An in-memory ``ReadingListPort`` for testing the domain and the tools without the SDK."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from instapaper_mcp.domain.errors import ArticleNotFoundError
from instapaper_mcp.domain.models import Article, ArticleList, ArticlePage, Highlight


@dataclass
class InMemoryReadingList:
    """Keeps articles per list and highlights per article; records every call.

    Set ``error`` to make every call raise it instead.
    """

    articles: dict[ArticleList, list[Article]] = field(
        default_factory=lambda: {ArticleList.UNREAD: [], ArticleList.ARCHIVE: []}
    )
    highlights: dict[int, list[Highlight]] = field(default_factory=dict)
    calls: list[tuple] = field(default_factory=list)
    error: Exception | None = None

    def _record(self, *call: object) -> None:
        self.calls.append(call)
        if self.error is not None:
            raise self.error

    def _find(self, article_id: int) -> tuple[ArticleList, int]:
        for article_list, articles in self.articles.items():
            for index, article in enumerate(articles):
                if article.id == article_id:
                    return article_list, index
        raise ArticleNotFoundError()

    def list_articles(self, article_list: ArticleList, limit: int, offset: int) -> ArticlePage:
        self._record("list_articles", article_list, limit, offset)
        articles = self.articles[article_list]
        return ArticlePage(total=len(articles), articles=tuple(articles[offset : offset + limit]))

    def save_article(self, url: str, title: str | None, tags: Sequence[str]) -> Article:
        self._record("save_article", url, title, tuple(tags))
        unread = self.articles[ArticleList.UNREAD]
        existing = next((a for a in unread if a.url == url), None)
        if existing is not None:
            unread.remove(existing)
            article = replace(existing, tags=_merge(existing.tags, tags))
        else:
            next_id = 1 + max((a.id for a in self._all()), default=0)
            article = Article(next_id, title, url, None, 0.0, tuple(tags))
        unread.insert(0, article)
        return article

    def add_tags(self, article_id: int, tags: Sequence[str]) -> list[str]:
        self._record("add_tags", article_id, tuple(tags))
        article_list, index = self._find(article_id)
        article = self.articles[article_list][index]
        updated = replace(article, tags=_merge(article.tags, tags))
        self.articles[article_list][index] = updated
        return list(updated.tags)

    def list_highlights(self, article_id: int) -> list[Highlight]:
        self._record("list_highlights", article_id)
        self._find(article_id)
        return list(self.highlights.get(article_id, []))

    def _all(self) -> list[Article]:
        return [article for articles in self.articles.values() for article in articles]


def _merge(existing: Sequence[str], added: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys([*existing, *added]))
