"""Unit tests for the domain's input validation (no SDK, no FastMCP)."""

import pytest

from instapaper_mcp.domain import validation
from instapaper_mcp.domain.errors import DomainError, InvalidInputError


@pytest.mark.parametrize("article_id", [1, 123456789])
def test_check_article_id_accepts_positive(article_id: int) -> None:
    validation.check_article_id(article_id)


@pytest.mark.parametrize("article_id", [0, -1])
def test_check_article_id_rejects_non_positive(article_id: int) -> None:
    with pytest.raises(InvalidInputError) as excinfo:
        validation.check_article_id(article_id)
    assert str(excinfo.value) == f"article_id must be a positive integer (got {article_id})."


def test_invalid_input_is_a_domain_error() -> None:
    assert issubclass(InvalidInputError, DomainError)


def test_check_length() -> None:
    validation.check_length("x", "abc", 3)
    with pytest.raises(InvalidInputError) as excinfo:
        validation.check_length("x", "abcd", 3)
    assert str(excinfo.value) == "x must be at most 3 characters (got 4)."


@pytest.mark.parametrize(("limit", "offset"), [(1, 0), (validation.MAX_LIMIT, 1000)])
def test_check_page_accepts_bounds(limit: int, offset: int) -> None:
    validation.check_page(limit, offset)


@pytest.mark.parametrize(
    ("limit", "offset", "message"),
    [
        (0, 0, "limit must be between 1 and 500 (got 0)."),
        (501, 0, "limit must be between 1 and 500 (got 501)."),
        (25, -1, "offset must be 0 or greater (got -1)."),
    ],
)
def test_check_page_rejects(limit: int, offset: int, message: str) -> None:
    with pytest.raises(InvalidInputError) as excinfo:
        validation.check_page(limit, offset)
    assert str(excinfo.value) == message


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://example.com", "https://example.com"),
        ("  HTTP://example.com/a \n", "HTTP://example.com/a"),
    ],
)
def test_normalize_url(url: str, expected: str) -> None:
    assert validation.normalize_url(url) == expected


@pytest.mark.parametrize("url", ["example.com", "ftp://x", "", "  ", "javascript:alert(1)"])
def test_normalize_url_rejects_non_http(url: str) -> None:
    with pytest.raises(InvalidInputError) as excinfo:
        validation.normalize_url(url)
    assert str(excinfo.value) == (
        "url must start with http:// or https:// (e.g. https://example.com)."
    )


def test_normalize_url_rejects_too_long() -> None:
    url = "https://e.com/" + "a" * validation.MAX_URL_LENGTH
    with pytest.raises(InvalidInputError, match="url must be at most 2048 characters"):
        validation.normalize_url(url)


@pytest.mark.parametrize(
    ("title", "expected"), [(None, None), ("", None), ("   ", None), (" A ", "A")]
)
def test_normalize_title(title: str | None, expected: str | None) -> None:
    assert validation.normalize_title(title) == expected


def test_normalize_title_limit_applies_after_stripping() -> None:
    title = "t" * validation.MAX_TITLE_LENGTH
    assert validation.normalize_title(f"  {title}  ") == title
    with pytest.raises(InvalidInputError, match="title must be at most 500 characters"):
        validation.normalize_title(title + "t")


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        (None, []),
        ([], []),
        (["", "  "], []),
        ([" python ", "", "ai", "python", "ai "], ["python", "ai"]),
    ],
)
def test_normalize_tag_names(tags: list[str] | None, expected: list[str]) -> None:
    assert validation.normalize_tag_names(tags) == expected


def test_normalize_tag_names_rejects_long_name() -> None:
    with pytest.raises(InvalidInputError) as excinfo:
        validation.normalize_tag_names(["x" * (validation.MAX_TAG_LENGTH + 1)])
    assert str(excinfo.value) == "each tag name must be at most 100 characters (got 101)."


def test_normalize_tag_names_rejects_too_many() -> None:
    tags = [f"t{index}" for index in range(validation.MAX_TAGS + 1)]
    with pytest.raises(InvalidInputError) as excinfo:
        validation.normalize_tag_names(tags)
    assert str(excinfo.value) == "tags must contain at most 50 names (got 51)."
