"""Canonical loopback OAuth origins; never derive redirect targets from headers."""
from __future__ import annotations

import os
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def is_local_oauth_request(request: Request) -> bool:
    if (request.url.hostname or "").lower() not in _LOOPBACK:
        return False
    forwarded = request.headers.get("x-forwarded-host", "").strip()
    if not forwarded:
        return True
    # A public proxy can connect to loopback. It must still use public OAuth
    # settings; headers never become an authorization redirect destination.
    try:
        return urlsplit("//" + forwarded).hostname in _LOOPBACK
    except ValueError:
        return False


def local_oauth_origins() -> tuple[str, str]:
    origins = (
        os.getenv("LOCAL_API_ORIGIN", "http://localhost:8010").strip().rstrip("/"),
        os.getenv("LOCAL_FRONTEND_ORIGIN", "http://localhost:3000").strip().rstrip("/"),
    )
    parsed = []
    try:
        for origin in origins:
            url = urlsplit(origin)
            if (url.scheme not in {"http", "https"} or url.hostname not in _LOOPBACK
                    or url.username is not None or url.password is not None
                    or url.path or url.query or url.fragment or url.port is None):
                raise ValueError()
            parsed.append(url)
        if parsed[0].hostname != parsed[1].hostname:
            raise ValueError()
    except ValueError:
        raise HTTPException(
            status_code=503,
            detail="Local OAuth origins must use the same loopback hostname and explicit ports",
        ) from None
    return origins


def local_oauth_callback_url(provider: str) -> str:
    if provider not in {"google", "line"}:
        raise ValueError("Unsupported OAuth provider")
    api_origin, _ = local_oauth_origins()
    return f"{api_origin}/api/auth/{provider}/callback"


def local_oauth_start_redirect(request: Request, provider: str) -> str | None:
    if not is_local_oauth_request(request):
        return None
    if provider not in {"google", "line"}:
        raise ValueError("Unsupported OAuth provider")
    api_origin, frontend_origin = local_oauth_origins()
    forwarded = request.headers.get("x-forwarded-host", "").strip()
    if forwarded and forwarded.lower() != urlsplit(frontend_origin).netloc.lower():
        raise HTTPException(status_code=400, detail="Use the configured local frontend origin for OAuth")
    # Set state only after reaching the canonical cookie host. The same rule
    # applies to both providers and also corrects direct 127.0.0.1 requests.
    if forwarded or str(request.base_url).rstrip("/") != api_origin:
        suffix = "?mode=link" if request.query_params.get("mode") == "link" else ""
        return f"{api_origin}/api/auth/{provider}/login{suffix}"
    return None
