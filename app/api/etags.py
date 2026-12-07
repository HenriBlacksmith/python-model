import hashlib


def compute_etag(payload: str) -> str:
    """Compute a strong ETag header value for a serialized response body."""
    return f'"{hashlib.sha256(payload.encode()).hexdigest()}"'


def if_none_match_matches(header_value: str | None, etag: str) -> bool:
    """Evaluate an If-None-Match header against an ETag (RFC 9110).

    Both exact matches and the "*" wildcard match. Weak candidates
    (prefixed with "W/") never match, keeping the comparison strong.
    """
    if header_value is None:
        return False
    return any(
        candidate.strip() in (etag, "*") for candidate in header_value.split(",")
    )
