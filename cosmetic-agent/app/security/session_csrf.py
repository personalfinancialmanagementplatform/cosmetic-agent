"""Cookie-session origin checks, independent of proxy routing and authentication."""
from __future__ import annotations

from collections.abc import Collection

_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def session_csrf_rejection(
    *,
    method: str,
    has_session_cookie: bool,
    origin: str,
    fetch_site: str,
    trusted_origins: Collection[str],
) -> str | None:
    """Return a stable rejection code without exposing cookies or configuration.

    Origin is supplied by the browser, not reconstructed from Host or forwarded
    headers. An explicit deployment allowlist is the only origin authority.
    This preserves the existing non-browser behavior when both browser headers
    are absent; authentication remains the responsibility of the endpoint.
    """
    if method not in _MUTATING_METHODS or not has_session_cookie:
        return None
    if fetch_site.lower() == "cross-site":
        return "session_cross_site_request"
    if origin and origin.rstrip("/") not in trusted_origins:
        return "session_origin_not_allowed"
    return None
