"""Smoke test: the package and its runtime dependencies import."""


def test_imports() -> None:
    import fastmcp  # noqa: F401
    import instapaper  # noqa: F401

    import instapaper_mcp.server  # noqa: F401
