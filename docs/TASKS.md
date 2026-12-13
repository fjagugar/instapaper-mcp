# Instapaper MCP — Implementation tasks

## Context

Local MCP server in Python with **FastMCP** and **stdio** transport that exposes five tools over the user's Instapaper account:

1. List unread articles.
2. List archived articles.
3. Add a new article, optionally with tags.
4. Add tags to an article that is already saved.
5. Get the highlights of a saved article.

Nothing else: no folders, no archiving action (the tools only read the archive section, they never archive articles). Highlights can only be read, never created or deleted. Tags can only be added: removing tags, renaming tags and listing articles by tag are out of scope.

### API details (Instapaper API v2)

- Base URL: `https://www.instapaper.com/api/2`
- Auth: header `Authorization: Bearer <INSTAPAPER_ACCESS_TOKEN>` (personal access token generated at https://www.instapaper.com/developers/applications).
- Official Python SDK: package `instapaper-api` (import `from instapaper import Instapaper`). Repo: https://github.com/Instapaper/instapaper-api-python
- OpenAPI spec: https://www.instapaper.com/api/2/openapi.json

**List unread — `GET /bookmarks`**
- Without `section` → defaults to `home` (= unread articles).
- `limit`: integer, default 25, min 1, max 500.
- `offset`: integer, default 0.
- Response: `{ "bookmarks": [Bookmark], "total": int }`.
- Useful `Bookmark` fields: `id`, `url`, `title`, `description`, `progress.percentage` (0.0–1.0), `time`. `url`, `title` and `description` may be `null`.

**List archived — `GET /bookmarks?section=archive`**
- Same `limit` and `offset` (and same bounds) as `home`.
- Same response: `{ "bookmarks": [Bookmark], "total": int }`.
- Archived articles only; deleted articles do not appear in this section.
- In the SDK: `client.bookmarks.list(section="archive", limit=..., offset=...)`.

**Add — `POST /bookmarks`** (JSON)
- Minimal body: `{ "url": "https://..." }`. `title` is optional (if it is not sent, Instapaper fetches it and the response takes longer).
- 200 response: the created `Bookmark`.
- A URL that is already saved does NOT create a duplicate: the existing one is updated and moves to the top of the list.

**Highlights — `GET /bookmarks/{id}/highlights`**
- Response: `{ "highlights": [Highlight] }`.
- `Highlight` fields: `id`, `bookmark_id`, `text`, `note` (may be `null`), `position` (which occurrence of `text` in the article body is highlighted, counting from 0), `time` (unix seconds).
- In the SDK: `client.highlights.list(bookmark_id) -> list[Highlight]`.

**Errors**: body `{ "error": { "code": int, "message": str } }`. Do not match on `message` (it may change).
- 400 invalid argument · 401 invalid token · 403 application suspended or not approved · 429 rate limit (retry later) · 500 unexpected error.

### General constraints

- Python ≥ 3.11, managed with `uv`.
- **Never write to stdout** (it is the MCP protocol channel with stdio). No `print()`; logs go through `logging` to stderr.
- The token is never written to logs, error messages or the repository.
- Type hints everywhere and clear docstrings on the tools (they are what the model reads to decide how to use them).

---

## Task 1 — Set up the project

- `uv init --package instapaper-mcp`.
- Dependencies: `fastmcp`, `instapaper-api`.
- Development dependencies: `pytest`, `ruff`.
- Structure:
  ```
  src/instapaper_mcp/__init__.py
  src/instapaper_mcp/server.py
  tests/
  .env.example        # INSTAPAPER_ACCESS_TOKEN=
  .gitignore          # includes .env
  README.md
  ```

**Done when:** `uv run python -c "import fastmcp, instapaper"` works and `uv run ruff check` passes.

## Task 2 — Configuration and client

- Read `INSTAPAPER_ACCESS_TOKEN` from the environment variables at startup.
- If it is missing or empty: exit with a clear message on stderr (e.g. "INSTAPAPER_ACCESS_TOKEN is not set; generate a token at instapaper.com/developers/applications") and a non-zero exit code.
- Create a single `Instapaper(token)` instance reused by the tools.
- Create `mcp = FastMCP("instapaper")` in `server.py` and a `main()` that calls `mcp.run()` (stdio).
- Expose `main` as a script in `pyproject.toml` (`instapaper-mcp = "instapaper_mcp.server:main"`).

**Done when:** starting without a token gives the readable error, with no traceback.

## Task 3 — Tool `list_unread_articles`

- Signature: `list_unread_articles(limit: int = 25, offset: int = 0) -> dict`.
- Validate `1 <= limit <= 500` and `offset >= 0`.
- Call the API without `section` (`home` section).
- Return a compact shape so as not to waste context:
  ```json
  {
    "total": 42,
    "articles": [
      {"id": 1, "title": "...", "url": "...", "description": "...", "progress": 0.3}
    ]
  }
  ```
- Docstring: explain that it returns the unread articles, paginated, and how to use `offset` to request more.

**Done when:** it returns the shape above and handles `null` fields without breaking.

## Task 4 — Tool `add_article`

- Signature: `add_article(url: str, title: str | None = None) -> dict`.
- Validate that `url` starts with `http://` or `https://`; otherwise, `ToolError` with a clear message.
- Call `POST /bookmarks` with `url` and, if given, `title`.
- Return the article in the same compact shape as in task 3.
- Docstring: mention that if the URL already exists it is not duplicated, it is moved to the top.

**Done when:** adding the same URL twice gives no error and returns the same `id`.

## Task 5 — Error handling

- Catch the SDK exceptions (or the HTTP codes) and turn them into `fastmcp.exceptions.ToolError` with messages that are useful to the model:
  - 401 → "Instapaper token is invalid or revoked."
  - 403 → "The Instapaper application is suspended or not approved."
  - 429 → "Instapaper rate limit reached; try again later."
  - 400 → "Invalid request: <detail without sensitive data>."
  - 500 / network errors → "Temporary Instapaper error; try again."
- Log the error to stderr with `logging` (without the token).

**Done when:** there is no `print()` in the code and every error code has its message.

## Task 6 — Tests

- Mock the Instapaper client (no network).
- Test the tools through FastMCP's in-memory client (`from fastmcp import Client`; `async with Client(mcp) as c: await c.call_tool(...)`).
- Minimum cases:
  - list: happy path, empty list, `null` fields, `limit` out of range.
  - add: happy path, with and without `title`, invalid URL.
  - errors: 401, 403, 429, 500.
  - startup without a token.

**Done when:** `uv run pytest` passes with no internet connection.

## Task 7 — Real test, installation and README

- Test against the real account with `fastmcp dev src/instapaper_mcp/server.py` (MCP Inspector, STDIO transport).
- Install in Claude Code:
  `fastmcp install claude-code src/instapaper_mcp/server.py --env-file .env`
  (Claude Desktop alternative: `fastmcp install claude-desktop ... --env-file .env`).
- README with: what it does, how to generate the token, how to install, how to run the tests, and a warning that the token is stored in the client's configuration.

**Done when:** in Claude Code, "what do I have unread in Instapaper?" returns the list and "save https://example.com to Instapaper" adds it.

## Task 8 (optional) — Token in the macOS Keychain

- Add the `keyring` dependency.
- If `INSTAPAPER_ACCESS_TOKEN` is not defined, look up `keyring.get_password("instapaper-mcp", "token")`.
- Document in the README how to store it: `uv run python -c "import keyring; keyring.set_password('instapaper-mcp', 'token', 'YOUR_TOKEN')"`.

**Done when:** the server starts without `.env` if the token is in the Keychain.

## Task 9 — Tool `list_archived_articles`

- Goal: the user archives the articles they liked and wants to be able to get them back. The tool returns the archived (and not deleted) articles; deleted articles do not appear in the API's `archive` section.
- Signature: `list_archived_articles(limit: int = 25, offset: int = 0) -> dict`.
- Same validation (`1 <= limit <= 500`, `offset >= 0`), same compact shape `{"total", "articles": [{id, title, url, description, progress}]}` and same error handling (Task 5) as `list_unread_articles`.
- Call the SDK with `section="archive"` (`client.bookmarks.list(*, section=..., limit=..., offset=...)` accepts `home`, `archive`, `liked`, `folder`, `tag`).
- Docstring: explain that it returns the archived articles (the ones the user has read and kept for reference), paginated, how to use `offset`, and that it does not include unread ones (that is what `list_unread_articles` is for).
- Avoid duplicated code: extract a helper shared with `list_unread_articles`.
- Tests (no network, through FastMCP's in-memory client and the fixture in `tests/conftest.py`): happy path checking that `section=archive` is requested, empty list, `null` fields, `limit`/`offset` out of range, one error case (401). Check that `list_unread_articles` still does not ask for `archive` (no `section`, or `home`).
- README: add the tool to the list of what the server does and an example prompt ("Which articles do I have archived in Instapaper?").
- Out of scope: archiving articles, the `liked` section and folders.

**Done when:** the tool returns the archived articles in the compact shape, and `uv run ruff check` and `uv run pytest` pass with no network.

## Task 10 — Tags on articles

- Goal: let the user tag an article when saving it, and add tags to an article that is already saved.
- SDK: `client.bookmarks.save(url, *, title=..., tags=[names])` sends `"tags": [{"name": ...}]` in `POST /bookmarks`; `client.bookmarks.update_tags(bookmark_id, add=[names])` calls `POST /bookmarks/{id}/tags` with `{"add_tags": [{"name": ...}]}` and returns `TagChanges`, whose `tags` is the article's full tag list after the change. Tags that don't exist are created.
- Compact shape: add `"tags": [<tag names>]` (`[]` when none) to every article returned by the listing tools and `add_article`.
- `add_article(url, title=None, tags: list[str] | None = None)`: normalize names (strip, drop empties, de-duplicate keeping order); send `tags` only if some name is left. If the URL is already saved, the tags are applied to the existing article.
- New tool `add_tags_to_article(article_id: int, tags: list[str]) -> dict`: validate `article_id > 0` and at least one non-empty tag (same normalization, shared helper), otherwise `ToolError`. Returns `{"article_id", "tags": [all tag names on the article after the change]}`. Nothing else: the API's list of "created" tags is not exposed, because the real API includes every added tag there, even ones that already existed. It only adds tags, never removes them.
- Errors as in Task 5, plus: a 404 from `add_tags_to_article` → "Article not found: check the article id." (other tools keep the generic message).
- Tests (no network, in-memory client, `tests/conftest.py` fixture): request body with and without `tags`, normalization, `POST /bookmarks/{id}/tags` body, the exact result `{"article_id", "tags"}`, empty tag list, invalid id, 401 and 404, and `tags` in the listings (`[]` for bookmarks without tags).
- README: the new tool, the `tags` parameter and example prompts ("Save https://example.com to Instapaper with the tags python and ai", "Tag article 123 in Instapaper with to-review").
- Out of scope: removing or renaming tags, listing articles by tag.

**Done when:** both ways of tagging work and return tags, and `uv run ruff check` and `uv run pytest` pass with no network.

## Task 11 — Tool `get_article_highlights`

- Goal: let the agent read the highlights the user made on an article. The agent finds the article's id with `list_unread_articles`, `list_archived_articles` or `add_article`: they already return it as `id` (the bookmark id); keep it that way, and no tool docstring calls it anything else.
- Signature: `get_article_highlights(article_id: int) -> dict` (`article_id`, as in `add_tags_to_article`).
- Validate `article_id > 0`, otherwise `ToolError` (same message as `add_tags_to_article`, through a shared helper).
- Call `client.highlights.list(article_id)` and return, in the order the API gives them:
  ```json
  {
    "article_id": 123,
    "total": 2,
    "highlights": [
      {"id": 1, "text": "...", "note": null}
    ]
  }
  ```
  The per-highlight reduction lives in a `compact_highlight` helper next to `compact_bookmark`. The API's `position` and `time` are not exposed: they are not useful to the model. `note` is `null` when absent; `highlights` is `[]` and `total` 0 when the article has none.
- Docstring: what it returns, where to get `article_id` (the three tools), that `note` is the user's own comment and may be null, and that it is read-only.
- Errors as in Task 5, plus a 404 → "Article not found: check the article id." (The SDK documents 404 as "no such endpoint" and answers 400 for other unknown ids, so the real API may answer 400 for an unknown article; only 404 is mapped.)
- Tests (no network, in-memory client, `tests/conftest.py` fixture, new file `tests/test_highlights.py`): happy path (`GET /bookmarks/{id}/highlights`, exact result without `position`/`time`, order kept), null note, empty list, `article_id` 0 and negative (no request made), 401, 404, 500, and the tool appears in `list_tools`.
- README: the new tool and example prompts ("Show me my highlights from article 123 in Instapaper", "What did I highlight in the last article I archived?").
- Out of scope: creating or deleting highlights, listing highlights across all articles.

**Done when:** the tool returns the highlights in the shape above, and `uv run ruff check`, `uv run ruff format --check` and `uv run pytest` pass with no network.

---

## Manual prerequisite (done by the user)

Generate the personal access token at https://www.instapaper.com/developers/applications → "Generate access token". It is shown only once: save it in `.env` (or in the Keychain) right away.
