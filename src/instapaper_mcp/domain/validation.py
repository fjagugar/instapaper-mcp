"""Input validation and normalization. Every failure raises ``InvalidInputError``."""

from collections.abc import Iterable

from instapaper_mcp.domain.errors import InvalidInputError

MAX_LIMIT = 500
MAX_URL_LENGTH = 2048
MAX_TITLE_LENGTH = 500
MAX_TAG_LENGTH = 100
MAX_TAGS = 50


def check_article_id(article_id: int) -> None:
    """Raise ``InvalidInputError`` unless ``article_id`` is a positive integer."""
    if article_id <= 0:
        raise InvalidInputError(f"article_id must be a positive integer (got {article_id}).")


def check_length(field: str, value: str, max_length: int) -> None:
    """Raise ``InvalidInputError`` if ``value`` is longer than ``max_length`` characters."""
    if len(value) > max_length:
        raise InvalidInputError(
            f"{field} must be at most {max_length} characters (got {len(value)})."
        )


def check_page(limit: int, offset: int) -> None:
    """Raise ``InvalidInputError`` unless ``1 <= limit <= MAX_LIMIT`` and ``offset >= 0``."""
    if not 1 <= limit <= MAX_LIMIT:
        raise InvalidInputError(f"limit must be between 1 and {MAX_LIMIT} (got {limit}).")
    if offset < 0:
        raise InvalidInputError(f"offset must be 0 or greater (got {offset}).")


def normalize_url(url: str) -> str:
    """Return ``url`` stripped, checking it is http(s) and not too long."""
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise InvalidInputError(
            "url must start with http:// or https:// (e.g. https://example.com)."
        )
    check_length("url", url, MAX_URL_LENGTH)
    return url


def normalize_title(title: str | None) -> str | None:
    """Return ``title`` stripped, or ``None`` when missing or blank; check its length."""
    title = title.strip() if title else None
    if not title:
        return None
    check_length("title", title, MAX_TITLE_LENGTH)
    return title


def normalize_tag_names(tags: Iterable[str] | None) -> list[str]:
    """Strip each tag name, drop empty ones and remove duplicates, keeping the order.

    Returns an empty list when ``tags`` is ``None`` or has no non-empty name.

    Raises:
        InvalidInputError: if a name is longer than ``MAX_TAG_LENGTH`` characters, or
            there are more than ``MAX_TAGS`` distinct names.
    """
    names: list[str] = []
    for tag in tags or []:
        name = tag.strip()
        if name and name not in names:
            check_length("each tag name", name, MAX_TAG_LENGTH)
            names.append(name)
    if len(names) > MAX_TAGS:
        raise InvalidInputError(f"tags must contain at most {MAX_TAGS} names (got {len(names)}).")
    return names
