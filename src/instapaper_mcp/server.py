"""Composition root: wires the Instapaper SDK adapter, the use cases and the MCP tools.

``mcp`` is the FastMCP app (``fastmcp install src/instapaper_mcp/server.py`` and the
``instapaper-mcp`` script use it); ``main()`` serves it over stdio.

Never write to stdout here: it is the MCP protocol channel. Logs go to stderr.
"""

import logging
import sys
from functools import cache

from instapaper import Instapaper

from instapaper_mcp.adapters.instapaper_sdk import InstapaperSDKAdapter
from instapaper_mcp.api.tools import UNTRUSTED_CONTENT_NOTE, create_mcp_server
from instapaper_mcp.config import ConfigError, load_token
from instapaper_mcp.domain.services import ReadingListService

__all__ = ["UNTRUSTED_CONTENT_NOTE", "get_client", "main", "mcp", "service"]

logger = logging.getLogger("instapaper_mcp")


@cache
def get_client() -> Instapaper:
    """Return the shared Instapaper client, creating it on first use.

    Every tool reuses this single instance. Creating it makes no network request.

    Raises:
        ConfigError: if no token is found in ``INSTAPAPER_ACCESS_TOKEN`` or the keyring.
    """
    return Instapaper(load_token())


# The adapter gets ``get_client`` itself, not a client: the token is only loaded on the
# first tool call (or by ``main()``), never at import time.
service = ReadingListService(InstapaperSDKAdapter(get_client))
mcp = create_mcp_server(service)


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
