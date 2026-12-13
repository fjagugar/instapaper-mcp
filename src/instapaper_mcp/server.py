"""FastMCP server exposing Instapaper tools over stdio.

Never write to stdout here: it is the MCP protocol channel. Logs go to stderr.
"""

import logging
import sys
from functools import cache
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from instapaper import Bookmark, Highlight, Instapaper

from instapaper_mcp.config import ConfigError, load_token
from instapaper_mcp.errors import MSG_NOT_FOUND, instapaper_errors

logger = logging.getLogger("instapaper_mcp")

mcp = FastMCP("instapaper")


@cache
def get_client() -> Instapaper:
    """Return the shared Instapaper client, creating it on first use.

    Every tool reuses this single instance. Creating it makes no network request.

    Raises:
        ConfigError: if no token is found in ``INSTAPAPER_ACCESS_TOKEN`` or the keyring.
    """
    return Instapaper(load_token())


MAX_LIMIT = 500


def compact_bookmark(bookmark: Bookmark) -> dict[str, Any]:
    """Reduce a bookmark to the few fields the model needs, to save context.

    ``title``, ``url`` and ``description`` may be ``None``; ``progress`` is a float
    from 0.0 (not started) to 1.0 (finished); ``tags`` is the list of tag names
    (empty when the article has none).
    """
    return {
        "id": bookmark.id,
        "title": bookmark.title,
        "url": bookmark.url,
        "description": bookmark.description,
        "progress": bookmark.progress.percentage,
        "tags": [tag.name for tag in bookmark.tags],
    }


def compact_highlight(highlight: Highlight) -> dict[str, Any]:
    """Reduce a highlight to the fields the model needs.

    ``note`` is the user's own comment on the highlight, or ``None``; ``position`` is
    which occurrence of ``text`` in the article body is highlighted, counting from 0;
    ``time`` is when it was made, in unix seconds.
    """
    return {
        "id": highlight.id,
        "text": highlight.text,
        "note": highlight.note,
        "position": highlight.position,
        "time": highlight.time,
    }


def check_article_id(article_id: int) -> None:
    """Raise ``ToolError`` unless ``article_id`` is a positive integer."""
    if article_id <= 0:
        raise ToolError(f"article_id must be a positive integer (got {article_id}).")


def normalize_tag_names(tags: list[str] | None) -> list[str]:
    """Strip each tag name, drop empty ones and remove duplicates, keeping the order.

    Returns an empty list when ``tags`` is ``None`` or has no non-empty name.
    """
    names: list[str] = []
    for tag in tags or []:
        name = tag.strip()
        if name and name not in names:
            names.append(name)
    return names


def list_bookmarks_page(section: str | None, limit: int, offset: int) -> dict[str, Any]:
    """Fetch one page of an Instapaper list and return it in the compact shape.

    Shared by the listing tools. ``section`` is passed to the API as is (``None`` means
    the default ``home`` list).

    Raises:
        ToolError: if ``limit`` is not between 1 and 500, ``offset`` is negative, or the
            API call fails.
    """
    if not 1 <= limit <= MAX_LIMIT:
        raise ToolError(f"limit must be between 1 and {MAX_LIMIT} (got {limit}).")
    if offset < 0:
        raise ToolError(f"offset must be 0 or greater (got {offset}).")
    with instapaper_errors("list bookmarks"):
        page = get_client().bookmarks.list(section=section, limit=limit, offset=offset)
    return {
        "total": page.total,
        "articles": [compact_bookmark(bookmark) for bookmark in page.bookmarks],
    }


@mcp.tool
def list_unread_articles(limit: int = 25, offset: int = 0) -> dict[str, Any]:
    """List the articles saved in Instapaper that are still unread (the "home" list).

    Results are paginated, newest first. Each call returns one page of at most
    ``limit`` articles, starting after the first ``offset`` ones. ``total`` is the
    number of unread articles in the whole list, not just this page: to get the next
    page call again with ``offset`` increased by ``limit`` (e.g. 0, 25, 50, ...),
    until ``offset`` reaches ``total``.

    Args:
        limit: How many articles to return, between 1 and 500. Defaults to 25.
        offset: How many articles to skip from the start of the list. Defaults to 0.

    Returns:
        ``{"total": int, "articles": [{"id", "title", "url", "description",
        "progress", "tags"}]}``. ``title``, ``url`` and ``description`` may be null;
        ``progress`` is the fraction already read, from 0.0 to 1.0; ``tags`` is the
        list of the article's tag names (empty if it has none).
    """
    return list_bookmarks_page(None, limit, offset)


@mcp.tool
def list_archived_articles(limit: int = 25, offset: int = 0) -> dict[str, Any]:
    """List the articles the user has archived in Instapaper (the "archive" list).

    These are articles the user has already read and kept for reference; deleted
    articles are not included. Unread articles are not included either: use
    ``list_unread_articles`` for those.

    Results are paginated. Each call returns one page of
    at most ``limit`` articles, starting after the first ``offset`` ones. ``total`` is
    the number of archived articles in the whole list, not just this page: to get the
    next page call again with ``offset`` increased by ``limit`` (e.g. 0, 25, 50, ...),
    until ``offset`` reaches ``total``.

    Args:
        limit: How many articles to return, between 1 and 500. Defaults to 25.
        offset: How many articles to skip from the start of the list. Defaults to 0.

    Returns:
        ``{"total": int, "articles": [{"id", "title", "url", "description",
        "progress", "tags"}]}``, the same shape as ``list_unread_articles``. ``title``,
        ``url`` and ``description`` may be null; ``progress`` is the fraction read, from
        0.0 to 1.0; ``tags`` is the list of tag names (empty if none).
    """
    return list_bookmarks_page("archive", limit, offset)


@mcp.tool
def add_article(
    url: str, title: str | None = None, tags: list[str] | None = None
) -> dict[str, Any]:
    """Save a web page to the user's Instapaper unread list, optionally tagging it.

    If the URL is already saved, no duplicate is created: the existing article is
    updated and moved to the top of the unread list, and the same ``id`` is returned.
    Any ``tags`` given are then applied to that existing article.

    Args:
        url: Full address of the page, starting with ``http://`` or ``https://``.
        title: Optional title for the article. If omitted, Instapaper fetches it from
            the page, which makes the call slower.
        tags: Optional tag names to put on the article (e.g. ``["python", "ai"]``).
            Tags that don't exist yet are created. Names are trimmed; empty and
            repeated names are ignored.

    Returns:
        The saved article: ``{"id", "title", "url", "description", "progress",
        "tags"}``, the same shape as each item of ``list_unread_articles``. ``title``,
        ``url`` and ``description`` may be null; ``tags`` is the list of tag names.
    """
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ToolError("url must start with http:// or https:// (e.g. https://example.com).")
    tag_names = normalize_tag_names(tags)
    with instapaper_errors("save bookmark"):
        bookmark = get_client().bookmarks.save(url, title=title or None, tags=tag_names or None)
    return compact_bookmark(bookmark)


@mcp.tool
def add_tags_to_article(article_id: int, tags: list[str]) -> dict[str, Any]:
    """Add tags to an article already saved in Instapaper.

    Only adds tags: the article's existing tags are kept and none are ever removed.
    Tags that don't exist yet are created. Names are trimmed; empty and repeated names
    are ignored.

    Args:
        article_id: The article's ``id``, as returned by ``list_unread_articles``,
            ``list_archived_articles`` or ``add_article``.
        tags: Tag names to add (e.g. ``["to-review"]``); at least one non-empty name.

    Returns:
        ``{"article_id": int, "tags": [...]}``: ``tags`` holds the names of all the
        article's tags after the change.
    """
    check_article_id(article_id)
    tag_names = normalize_tag_names(tags)
    if not tag_names:
        raise ToolError("tags must contain at least one non-empty tag name.")
    with instapaper_errors("tag bookmark", not_found=MSG_NOT_FOUND):
        changes = get_client().bookmarks.update_tags(article_id, add=tag_names)
    return {
        "article_id": article_id,
        "tags": [tag.name for tag in changes.tags],
    }


@mcp.tool
def get_article_highlights(article_id: int) -> dict[str, Any]:
    """Get the highlights the user made on an article saved in Instapaper.

    Read-only: it never creates, changes or deletes highlights. Highlights are returned
    in the order Instapaper gives them.

    Args:
        article_id: The article's ``id``, as returned by ``list_unread_articles``,
            ``list_archived_articles`` or ``add_article``.

    Returns:
        ``{"article_id": int, "total": int, "highlights": [{"id", "text", "note",
        "position", "time"}]}``. ``text`` is the highlighted passage; ``note`` is the
        user's own comment on it, or null if they wrote none; ``position`` is which
        occurrence of ``text`` in the article is highlighted, counting from 0 (it tells
        apart passages whose text appears more than once); ``time`` is when it was made,
        in unix seconds. ``highlights`` is empty and ``total`` is 0 when the article has
        no highlights.
    """
    check_article_id(article_id)
    with instapaper_errors("list highlights", not_found=MSG_NOT_FOUND):
        highlights = get_client().highlights.list(article_id)
    return {
        "article_id": article_id,
        "total": len(highlights),
        "highlights": [compact_highlight(highlight) for highlight in highlights],
    }


def main() -> None:
    """Entry point: check the configuration, then serve MCP over stdio.

    Exits with status 1 and a readable message on stderr (no traceback) when the
    token is missing.
    """
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        get_client()
    except ConfigError as exc:
        logger.error("%s", exc)
        sys.exit(1)
    mcp.run()


if __name__ == "__main__":
    main()
