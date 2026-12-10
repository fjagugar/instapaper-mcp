# instapaper-mcp

Local MCP server (Python, [FastMCP](https://gofastmcp.com), stdio transport) that exposes two tools over your Instapaper account:

1. List unread articles.
2. Add a new article.

> Work in progress: see [`docs/TASKS.md`](docs/TASKS.md) for the implementation plan.

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.11.

```sh
uv sync                    # install dependencies
cp .env.example .env       # then fill in INSTAPAPER_ACCESS_TOKEN (never commit .env)
uv run ruff check          # lint
uv run pytest              # tests
```

## License

AGPL-3.0 — see [LICENSE](LICENSE).
