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

logger = logging.getLogger("instapaper_mcp")

mcp = FastMCP("instapaper")


@cache
def get_client() -> Instapaper:
    """Return the shared Instapaper client, creating it on first use.

    Every tool reuses this single instance. Creating it makes no network request.

    Raises:
        ConfigError: if ``INSTAPAPER_ACCESS_TOKEN`` is missing or empty.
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
    if not 1 <= limit <= MAX_LIMIT:
        raise ToolError(f"limit debe estar entre 1 y {MAX_LIMIT} (recibido: {limit}).")
    if offset < 0:
        raise ToolError(f"offset debe ser 0 o mayor (recibido: {offset}).")
    page = get_client().bookmarks.list(limit=limit, offset=offset)
    return {
        "total": page.total,
        "articles": [compact_bookmark(bookmark) for bookmark in page.bookmarks],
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
