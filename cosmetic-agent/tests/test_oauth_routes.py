from starlette.requests import Request

from app.api.routes.oauth import (
    OAuthRouteDependencies,
    _requested_local_return_origin,
    _stored_local_return_origin,
    create_oauth_router,
)


def test_oauth_router_preserves_four_operations():
    noop = lambda *args, **kwargs: None
    router = create_oauth_router(OAuthRouteDependencies(*([noop] * 5)))
    operations = sorted(
        (method, route.path)
        for route in router.routes
        for method in (route.methods or set())
        if method not in {"HEAD", "OPTIONS"}
    )
    assert operations == [
        ("GET", "/api/auth/google/callback"),
        ("GET", "/api/auth/google/login"),
        ("GET", "/api/auth/line/callback"),
        ("GET", "/api/auth/line/login"),
    ]


def test_local_oauth_return_origin_is_allowlisted():
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/auth/google/login",
            "headers": [(b"cookie", b"blink_oauth_return_origin=http://localhost:3000")],
            "query_string": b"return_origin=http%3A%2F%2Flocalhost%3A3000",
        }
    )
    assert _requested_local_return_origin(request) == "http://localhost:3000"
    assert _stored_local_return_origin(request) == "http://localhost:3000"


def test_external_oauth_return_origin_is_rejected():
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/auth/google/login",
            "headers": [(b"cookie", b"blink_oauth_return_origin=https://attacker.example")],
            "query_string": b"return_origin=https%3A%2F%2Fattacker.example",
        }
    )
    assert _requested_local_return_origin(request) == ""
    assert _stored_local_return_origin(request) == ""
