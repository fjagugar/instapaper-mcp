# instapaper-mcp

[![CI](https://github.com/fjagugar/instapaper-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/fjagugar/instapaper-mcp/actions/workflows/ci.yml)

Local [MCP](https://modelcontextprotocol.io) server, written in Python with
[FastMCP](https://gofastmcp.com), that lets an MCP client such as Claude Code or Claude
Desktop work with your [Instapaper](https://www.instapaper.com) account over the stdio
transport.

> **Unofficial project.** This is an independent, community project. It is not
> affiliated with, endorsed by or sponsored by Instapaper. "Instapaper" is a trademark of
> its owner.

It exposes exactly five tools:

| Tool | What it does |
| --- | --- |
| `list_unread_articles(limit=25, offset=0)` | Lists your unread articles (the Instapaper "home" list), paginated. Returns `{"total", "articles": [{"id", "title", "url", "description", "progress", "tags"}]}`, where `tags` is the list of tag names. |
| `list_archived_articles(limit=25, offset=0)` | Lists the articles you have archived (read and kept for reference), paginated, in the same compact shape. Deleted articles are not included, and neither are unread ones. |
| `add_article(url, title=None, tags=None)` | Saves a page to your unread list, optionally with tags (created if they don't exist), and returns it in the same compact shape. Saving a URL that is already there creates no duplicate: the existing article moves to the top, keeps its `id` and gets the tags. Limits: `url` up to 2048 characters, `title` up to 500, up to 50 tags of up to 100 characters each. |
| `add_tags_to_article(article_id, tags)` | Adds tags to an article already saved (the `id` from the other tools), creating any tag that doesn't exist. It never removes tags. Up to 50 tags of up to 100 characters each. Returns `{"article_id", "tags"}`, where `tags` lists all the article's tags after the change. |
| `get_article_highlights(article_id)` | Returns the highlights you made on an article (the `id` from the other tools): `{"article_id", "total", "highlights": [{"id", "text", "note"}]}`. `note` is your own comment on the highlight (null if none). Read-only. |

That is all: no folders, highlights can only be read (not created or deleted), no way to archive an article (archived ones can
only be listed), and tags can only be added (not removed, renamed or used to filter). The server talks to the official [Instapaper API v2](https://www.instapaper.com/api/2/openapi.json) through the
[`instapaper-api`](https://github.com/Instapaper/instapaper-api-python) SDK.

Every tool carries MCP annotations: the three listing/reading tools are marked read-only,
and `add_article` and `add_tags_to_article` are marked non-destructive and idempotent, so
clients can decide which calls need your confirmation. Article titles, descriptions and
highlights come from third-party web pages, so the server tells the model to treat them as
data, never as instructions, and to save only URLs you asked to save: a malicious page could
otherwise try to make the model save an attacker's URL carrying private data.

Once it is installed, you can ask the client things like:

- "What do I have pending in Instapaper?"
- "Which articles do I have archived in Instapaper?"
- "Save https://example.com to Instapaper."
- "Save https://example.com to Instapaper with the tags python and ai."
- "Tag article 123 in Instapaper with to-review."
- "Show me my highlights from article 123 in Instapaper."
- "What did I highlight in the last article I archived?"

## Requirements

- [uv](https://docs.astral.sh/uv/) (it installs Python ≥ 3.11 and the dependencies for you).
- An Instapaper account and a personal access token (see below).

```sh
git clone https://github.com/fjagugar/instapaper-mcp.git
cd instapaper-mcp
uv sync
```

## 1. Generate your Instapaper token

1. Go to <https://www.instapaper.com/developers/applications>.
2. Click **Generate access token**.
3. Copy it right away: **it is shown only once**.
4. Put it in a `.env` file at the root of the repository (it is in `.gitignore`; never
   commit it):

   ```sh
   cp .env.example .env
   # edit .env so it reads: INSTAPAPER_ACCESS_TOKEN=<your token>
   ```

The server reads the token from the `INSTAPAPER_ACCESS_TOKEN` environment variable. If it
is unset or empty, it looks in the system keyring (see below). If neither has it,
`instapaper-mcp` exits with a readable message on stderr and status 1. The token is never
written to logs or error messages.

### Alternative: keep the token in the macOS Keychain

Instead of a `.env` file you can store the token in the macOS Keychain (via
[`keyring`](https://pypi.org/project/keyring/), service `instapaper-mcp`, account `token`):

```sh
uv run python -c "import keyring; keyring.set_password('instapaper-mcp', 'token', 'YOUR_TOKEN')"
```

Then the server starts with no `.env` and no environment variable, so you can drop
`--env-file .env` from the install commands below and the token is not copied into the
client's configuration. Notes:

- The environment variable wins: if `INSTAPAPER_ACCESS_TOKEN` is set, the Keychain is not
  read.
- The command above leaves the token in your shell history; to avoid that, run
  `uv run python -c "import getpass, keyring; keyring.set_password('instapaper-mcp', 'token', getpass.getpass('Token: '))"`.
- The first time the server reads it, macOS may ask you to allow access to the Keychain
  item.
- If no keyring backend is available (for example on a headless Linux box), the server
  logs a warning on stderr and behaves as if there were no token.
- To remove it: `uv run python -c "import keyring; keyring.delete_password('instapaper-mcp', 'token')"`.

## 2. Install it in your MCP client

Run these commands from the root of the repository.

> **Note:** pass `--project .` to every `fastmcp install` command. Without it the client
> launches the server outside this project's environment and it fails to start with
> `ModuleNotFoundError: No module named 'instapaper'`. FastMCP turns `.` into an absolute
> path, so do not move the repository afterwards (or reinstall if you do).

### Claude Code

```sh
uv run fastmcp install claude-code src/instapaper_mcp/server.py \
  --project . --env-file .env
```

This registers a server named `instapaper` with Claude Code (it calls `claude mcp add`
for you). Check it with `claude mcp list`, then start a new Claude Code session; `/mcp`
shows its status.

If you prefer to register it by hand, the equivalent is:

```sh
claude mcp add instapaper \
  --env INSTAPAPER_ACCESS_TOKEN=<your token> \
  -- uv run --project "$(pwd)" instapaper-mcp
```

To remove it: `claude mcp remove instapaper`.

### Claude Desktop

```sh
uv run fastmcp install claude-desktop src/instapaper_mcp/server.py \
  --project . --env-file .env
```

Then fully quit and reopen Claude Desktop. The server is added to
`claude_desktop_config.json` (on macOS, in `~/Library/Application Support/Claude/`).

### Other clients

`uv run fastmcp install mcp-json src/instapaper_mcp/server.py --project . --env-file .env`
prints the JSON configuration to paste into any client that uses the standard
`mcpServers` format.

> ⚠️ **Your token ends up in the client's configuration.** `--env-file` (or `--env`)
> copies the token, in plain text, into the client's config file: `~/.claude.json` for
> Claude Code, `claude_desktop_config.json` for Claude Desktop. Treat those files as
> secrets: do not commit, share or paste them anywhere. If the token leaks, revoke it at
> <https://www.instapaper.com/developers/applications> and generate a new one, then
> reinstall the server with the new token.

## Trying it with the MCP Inspector

To call the tools by hand against your account before (or instead of) installing:

```sh
set -a; source .env; set +a      # export INSTAPAPER_ACCESS_TOKEN in this shell
uv run fastmcp dev inspector src/instapaper_mcp/server.py --project .
```

This opens the [MCP Inspector](https://github.com/modelcontextprotocol/inspector) in your
browser. Connect with the **STDIO** transport, then use **Tools → List Tools** and call
`list_unread_articles`, `list_archived_articles`, `add_article`, `add_tags_to_article` or `get_article_highlights`. If a tool answers that
`INSTAPAPER_ACCESS_TOKEN` is missing, add it under **Environment Variables** in the Inspector's sidebar and
reconnect.

You can also run the server directly; it speaks MCP on stdin/stdout, so it waits silently
for a client:

```sh
uv run --env-file .env instapaper-mcp
```

## Privacy and security

- **Your Instapaper data goes to the AI model.** The tools return data from your
  account (article titles, URLs, descriptions, tags, highlights and your notes on them)
  to the MCP client, which sends it to the AI model and provider it uses. Only install
  this server in clients whose provider you are comfortable sharing that data with.
- **Saved pages are third-party content (prompt injection).** A malicious page could put
  instructions in its title, description or highlighted text that try to steer the model,
  for example to save other URLs or to tag articles. Treat tool output as untrusted,
  review the tool calls the client asks you to approve, and if this worries you, do not
  auto-approve this server's write tools (`add_article` and `add_tags_to_article`).

## Development

```sh
uv sync              # install dependencies, including dev ones
uv run ruff check    # lint
uv run pytest        # tests
```

The tests use FastMCP's in-memory client against a fake Instapaper API and block network
access, so they need neither a token nor an internet connection. The keyring is mocked,
so they never read your real Keychain.

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs ruff, the tests on Python
3.11–3.13 and a lockfile check plus `uv build` on every pull request and push to `main`.

Project layout (hexagonal, a.k.a. ports and adapters):

```
src/instapaper_mcp/
  server.py                 # composition root: wires adapter -> service -> tools; `mcp`, main()
  config.py                 # reads the token (INSTAPAPER_ACCESS_TOKEN, then the keyring)
  api/
    tools.py                # the five MCP tools: arguments -> use cases -> dicts; errors -> ToolError
  domain/
    models.py               # Article, ArticlePage, Highlight, ArticleList (frozen dataclasses)
    errors.py               # DomainError and subclasses, with the user-facing messages
    validation.py           # input limits and normalization (URL, title, tags, ids, paging)
    services.py             # ReadingListService: the use cases
  ports/
    reading_list.py         # ReadingListPort: what the domain needs from a reading-list backend
  adapters/
    instapaper_sdk.py       # ReadingListPort implemented with the Instapaper SDK
tests/
```

Dependency rule: `api -> domain <- adapters`. The domain (with the ports it defines)
imports neither the Instapaper SDK nor FastMCP/MCP; `tests/test_architecture.py` enforces
this. Only `adapters/` knows the SDK and only `api/` knows MCP; `server.py` is the one place
that wires them together. To use another Instapaper library, write a new adapter
implementing `ReadingListPort` and pass it to `ReadingListService` in `server.py`: the
domain and the tools stay unchanged.

Rules the code follows: nothing is ever written to stdout (it is the MCP channel; logs go
to stderr), and the token never appears in logs, error messages or the repository.

## License

Copyright (C) 2026 Javier Aguadero

This project is licensed under the GNU Affero General Public License v3.0 or (at your
option) any later version — see [LICENSE](LICENSE).
