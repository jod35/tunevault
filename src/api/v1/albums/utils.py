from datetime import UTC
from email.utils import parsedate_to_datetime

from fastapi import Request

ARTWORK_CACHE_CONTROL = "public, max-age=86400, must-revalidate"


def etag_matches(header_value: str, etag: str) -> bool:
    """Compare an If-None-Match header using weak ETag comparison."""
    target = etag[2:].strip() if etag.startswith("W/") else etag
    for candidate in header_value.split(","):
        candidate = candidate.strip()
        if candidate == "*":
            return True
        if candidate.startswith("W/"):
            candidate = candidate[2:].strip()
        if candidate == target:
            return True
    return False


def is_not_modified(request: Request, etag: str, mtime: float) -> bool:
    if_none_match = request.headers.get("if-none-match")
    if if_none_match is not None:
        return etag_matches(if_none_match, etag)

    if_modified_since = request.headers.get("if-modified-since")
    if not if_modified_since:
        return False
    try:
        since = parsedate_to_datetime(if_modified_since)
    except (TypeError, ValueError, OverflowError):
        return False
    if since is None:
        return False
    if since.tzinfo is None:
        since = since.replace(tzinfo=UTC)
    return int(mtime) <= int(since.timestamp())
