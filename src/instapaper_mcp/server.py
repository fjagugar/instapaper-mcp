"""FastMCP server exposing Instapaper tools over stdio.

Never write to stdout here: it is the MCP protocol channel. Logs go to stderr.
"""

import logging
import sys
from functools import cache
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from instapaper import Bookmark, Instapaper

from instapaper_mcp.config import ConfigError, load_token
from instapaper_mcp.errors import instapaper_errors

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
    from 0.0 (not started) to 1.0 (finished).
    """
    return {
        "id": bookmark.id,
        "title": bookmark.title,
        "url": bookmark.url,
        "description": bookmark.description,
        "progress": bookmark.progress.percentage,
    }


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
        "progress"}]}``. ``title``, ``url`` and ``description`` may be null;
        ``progress`` is the fraction already read, from 0.0 to 1.0.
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
        "progress"}]}``, the same shape as ``list_unread_articles``. ``title``, ``url``
        and ``description`` may be null; ``progress`` is the fraction read, from 0.0
        to 1.0.
    """
    return list_bookmarks_page("archive", limit, offset)


@mcp.tool
def add_article(url: str, title: str | None = None) -> dict[str, Any]:
    """Save a web page to the user's Instapaper unread list.

    If the URL is already saved, no duplicate is created: the existing article is
    updated and moved to the top of the unread list, and the same ``id`` is returned.

    Args:
        url: Full address of the page, starting with ``http://`` or ``https://``.
        title: Optional title for the article. If omitted, Instapaper fetches it from
            the page, which makes the call slower.

    Returns:
        The saved article: ``{"id", "title", "url", "description", "progress"}``,
        the same shape as each item of ``list_unread_articles``. ``title``, ``url``
        and ``description`` may be null.
    """
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ToolError("url must start with http:// or https:// (e.g. https://example.com).")
    with instapaper_errors("save bookmark"):
        bookmark = get_client().bookmarks.save(url, title=title or None)
    return compact_bookmark(bookmark)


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
