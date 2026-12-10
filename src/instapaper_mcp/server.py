"""FastMCP server exposing Instapaper tools over stdio.

Never write to stdout here: it is the MCP protocol channel. Logs go to stderr.
"""

import logging
import sys
from functools import cache

from fastmcp import FastMCP
from instapaper import Instapaper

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
