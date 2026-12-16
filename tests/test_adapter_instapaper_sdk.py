"""Unit tests for the Instapaper SDK adapter: SDK -> domain models and errors.

The real SDK client runs on a fake transport (no network); no FastMCP involved.
"""

import logging

import pytest
from instapaper import (
    APIError,
    HTTPRequest,
    HTTPResponse,
    Instapaper,
    InstapaperConnectionError,
    InstapaperError,
)

from instapaper_mcp.adapters.instapaper_sdk import (
    InstapaperSDKAdapter,
    safe_detail,
    to_domain_error,
)
from instapaper_mcp.config import ConfigError
from instapaper_mcp.domain.errors import (
    MSG_BAD_REQUEST,
    MSG_FORBIDDEN,
    MSG_NOT_FOUND,
    MSG_RATE_LIMITED,
    MSG_TEMPORARY,
    MSG_UNAUTHORIZED,
    ArticleNotFoundError,
    BadRequestError,
    ForbiddenError,
    RateLimitedError,
    TemporaryBackendError,
    UnauthorizedError,
    UpstreamError,
)
from instapaper_mcp.domain.models import Article, ArticleList, ArticlePage, Highlight
from tests.conftest import TEST_TOKEN, FakeAPI

# A call that targets an article id, and one that doesn't.
CALLS = {
    "list_articles": (lambda a: a.list_articles(ArticleList.UNREAD, 25, 0), False),
    "save_article": (lambda a: a.save_article("https://e.com", None, []), False),
    "add_tags": (lambda a: a.add_tags(1, ["x"]), True),
    "list_highlights": (lambda a: a.list_highlights(1), True),
}


@pytest.fixture
def api() -> FakeAPI:
    return FakeAPI()


@pytest.fixture
def adapter(api: FakeAPI) -> InstapaperSDKAdapter:
    return InstapaperSDKAdapter(Instapaper(TEST_TOKEN, transport=api.transport))


# models


def test_list_articles_maps_bookmarks(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    api.respond_json(
        {
            "total": 9,
            "bookmarks": [
                {
                    "id": 1,
                    "url": "https://e.com/a",
                    "title": "A",
                    "description": "About",
                    "progress": {"percentage": 0.25, "timestamp": 1},
                    "tags": [{"id": 3, "name": "py", "slug": "py", "count": 1}],
                },
                {"id": 2, "progress": None},
            ],
        }
    )

    page = adapter.list_articles(ArticleList.ARCHIVE, 2, 4)

    assert page == ArticlePage(
        total=9,
        articles=(
            Article(1, "A", "https://e.com/a", "About", 0.25, ("py",)),
            Article(2, None, None, None, 0.0, ()),
        ),
    )
    assert "section=archive" in api.requests[0].url


def test_unread_sends_no_section(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    api.respond_json({"total": 0, "bookmarks": []})

    adapter.list_articles(ArticleList.UNREAD, 25, 0)

    assert "section" not in api.requests[0].url


def test_save_article_sends_only_given_fields(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    api.respond_json({"id": 5, "url": "https://e.com"})

    assert adapter.save_article("https://e.com", None, []) == Article(
        5, None, "https://e.com", None, 0.0, ()
    )
    assert api.requests[0].json() == {"url": "https://e.com"}


def test_add_tags_returns_all_names(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    tag = {"slug": "s", "count": 1}
    api.respond_json(
        {
            "tags": [{"id": 1, "name": "a", **tag}, {"id": 2, "name": "b", **tag}],
            "created_tags": [{"id": 2, "name": "b", **tag}],
        }
    )

    assert adapter.add_tags(7, ["b"]) == ["a", "b"]
    assert api.requests[0].json() == {"add_tags": [{"name": "b"}]}


def test_list_highlights_maps_and_drops_extra_fields(
    api: FakeAPI, adapter: InstapaperSDKAdapter
) -> None:
    api.respond_json(
        {
            "highlights": [
                {"id": 1, "bookmark_id": 7, "text": "t", "note": "n", "position": 0, "time": 1},
                {"id": 2, "bookmark_id": 7, "text": "u", "position": 1, "time": 2},
            ]
        }
    )

    assert adapter.list_highlights(7) == [Highlight(1, "t", "n"), Highlight(2, "u", None)]


# errors


@pytest.mark.parametrize("call", CALLS)
@pytest.mark.parametrize(
    ("status", "error_type", "message"),
    [
        (401, UnauthorizedError, MSG_UNAUTHORIZED),
        (403, ForbiddenError, MSG_FORBIDDEN),
        (429, RateLimitedError, MSG_RATE_LIMITED),
        (500, TemporaryBackendError, MSG_TEMPORARY),
        (503, TemporaryBackendError, MSG_TEMPORARY),
    ],
)
def test_status_mapping(
    api: FakeAPI,
    adapter: InstapaperSDKAdapter,
    caplog: pytest.LogCaptureFixture,
    call: str,
    status: int,
    error_type: type,
    message: str,
) -> None:
    api.respond_error(status)
    run, _ = CALLS[call]

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(error_type) as excinfo:
            run(adapter)

    assert str(excinfo.value) == message
    assert f"status={status}" in caplog.text
    assert "Instapaper " in caplog.text and " failed: " in caplog.text
    assert TEST_TOKEN not in caplog.text


@pytest.mark.parametrize("call", CALLS)
def test_not_found_only_for_article_calls(
    api: FakeAPI, adapter: InstapaperSDKAdapter, call: str
) -> None:
    api.respond_error(404, "Not found")
    run, article_specific = CALLS[call]

    with pytest.raises(Exception) as excinfo:
        run(adapter)

    if article_specific:
        assert isinstance(excinfo.value, ArticleNotFoundError)
        assert str(excinfo.value) == MSG_NOT_FOUND
    else:
        assert isinstance(excinfo.value, UpstreamError)
        assert str(excinfo.value) == "Instapaper returned an error (HTTP 404): Not found."


def test_status_decides_not_message(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    api.respond_error(401, "Rate limit exceeded")

    with pytest.raises(UnauthorizedError):
        adapter.list_articles(ArticleList.UNREAD, 25, 0)


def test_bad_request_detail(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    api.respond_error(400, "Invalid url.")

    with pytest.raises(BadRequestError) as excinfo:
        adapter.save_article("https://e.com", None, [])

    assert excinfo.value.detail == "Invalid url"
    assert str(excinfo.value) == MSG_BAD_REQUEST.format(detail="Invalid url")


def test_other_status_is_upstream_error(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    api.respond_error(402, "Quota exceeded")

    with pytest.raises(UpstreamError) as excinfo:
        adapter.list_articles(ArticleList.UNREAD, 25, 0)

    assert excinfo.value.status == 402
    assert str(excinfo.value) == "Instapaper returned an error (HTTP 402): Quota exceeded."


def test_network_error_is_temporary(api: FakeAPI, adapter: InstapaperSDKAdapter) -> None:
    def unreachable(request: HTTPRequest) -> HTTPResponse:
        raise InstapaperConnectionError("timed out")

    api.handler = unreachable

    with pytest.raises(TemporaryBackendError):
        adapter.list_articles(ArticleList.UNREAD, 25, 0)


def test_unknown_sdk_error_is_temporary() -> None:
    assert isinstance(to_domain_error(InstapaperError("?")), TemporaryBackendError)


def test_bad_request_redacts_bearer(
    api: FakeAPI, adapter: InstapaperSDKAdapter, caplog: pytest.LogCaptureFixture
) -> None:
    api.respond_error(400, f"bad header Bearer {TEST_TOKEN}")

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(BadRequestError) as excinfo:
            adapter.list_articles(ArticleList.UNREAD, 25, 0)

    assert TEST_TOKEN not in str(excinfo.value)
    assert "Bearer [redacted]" in str(excinfo.value)
    assert TEST_TOKEN not in caplog.text


def test_safe_detail_trims_long_messages() -> None:
    detail = safe_detail("x" * 500)
    assert len(detail) == 200
    assert detail.endswith("…")


@pytest.mark.parametrize("message", ["", "  ", "."])
def test_safe_detail_never_empty(message: str) -> None:
    assert safe_detail(message) == "invalid argument"


def test_upstream_error_from_api_error() -> None:
    error = to_domain_error(APIError(418, "teapot"))
    assert isinstance(error, UpstreamError)
    assert str(error) == "Instapaper returned an error (HTTP 418): teapot."


# lazy client


def test_client_factory_is_called_lazily(api: FakeAPI) -> None:
    calls: list[int] = []

    def factory() -> Instapaper:
        calls.append(1)
        return Instapaper(TEST_TOKEN, transport=api.transport)

    adapter = InstapaperSDKAdapter(factory)
    assert calls == []

    api.respond_json({"highlights": []})
    adapter.list_highlights(1)
    assert calls == [1]


def test_config_error_is_logged_and_propagated(caplog: pytest.LogCaptureFixture) -> None:
    def factory() -> Instapaper:
        raise ConfigError("no token configured")

    adapter = InstapaperSDKAdapter(factory)

    with caplog.at_level(logging.ERROR, logger="instapaper_mcp"):
        with pytest.raises(ConfigError, match="no token configured"):
            adapter.list_articles(ArticleList.UNREAD, 25, 0)

    assert "Instapaper list bookmarks failed: ConfigError" in caplog.text
