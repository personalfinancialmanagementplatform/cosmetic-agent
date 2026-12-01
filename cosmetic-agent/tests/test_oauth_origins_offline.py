"""No app composition, real provider, database, or model imports/calls."""
import os
import socket
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request

from tools.auth.oauth_origin import (
    is_local_oauth_request,
    local_oauth_callback_url,
    local_oauth_start_redirect,
)


def request(host="localhost:8010", *, forwarded="", query=""):
    headers = [(b"host", host.encode())]
    if forwarded:
        headers.append((b"x-forwarded-host", forwarded.encode()))
    return Request({
        "type": "http", "scheme": "http", "method": "GET", "path": "/api/auth/google/login",
        "root_path": "", "query_string": query.encode(), "headers": headers,
        "server": ("127.0.0.1", 8010), "client": ("127.0.0.1", 1),
    })


class OAuthOriginsTest(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "LOCAL_API_ORIGIN": "http://localhost:8010",
            "LOCAL_FRONTEND_ORIGIN": "http://localhost:3000",
            "AUTH_COOKIE_SECURE": "1",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        network = patch.object(socket, "create_connection", side_effect=AssertionError("network forbidden"))
        network.start()
        self.addCleanup(network.stop)

    def test_both_provider_proxy_starts_reach_same_cookie_host(self):
        for provider in ("google", "line"):
            incoming = request("127.0.0.1:8010", forwarded="localhost:3000", query="mode=link")
            self.assertEqual(local_oauth_start_redirect(incoming, provider),
                             f"http://localhost:8010/api/auth/{provider}/login?mode=link")
            self.assertEqual(local_oauth_callback_url(provider),
                             f"http://localhost:8010/api/auth/{provider}/callback")
            self.assertIsNone(local_oauth_start_redirect(request(), provider))

    def test_direct_wrong_loopback_host_is_canonicalized_before_state(self):
        self.assertEqual(local_oauth_start_redirect(request("127.0.0.1:8010"), "google"),
                         "http://localhost:8010/api/auth/google/login")

    def test_mismatched_configuration_fails_without_exposing_config(self):
        with patch.dict(os.environ, {"LOCAL_API_ORIGIN": "http://127.0.0.1:8010"}):
            with self.assertRaises(HTTPException) as caught:
                local_oauth_callback_url("google")
            self.assertEqual(caught.exception.status_code, 503)

    def test_redirect_targets_cannot_come_from_headers_or_external_config(self):
        for forwarded in ("attacker.example", "localhost.attacker.example", "localhost:3001"):
            incoming = request(forwarded=forwarded)
            if forwarded == "localhost:3001":
                with self.assertRaises(HTTPException):
                    local_oauth_start_redirect(incoming, "line")
            else:
                self.assertFalse(is_local_oauth_request(incoming))
                self.assertIsNone(local_oauth_start_redirect(incoming, "line"))
        for origin in ("http://user:secret@localhost:8010", "https://attacker.example:8010",
                       "http://localhost:8010/path", "http://localhost:8010?x=1"):
            with patch.dict(os.environ, {"LOCAL_API_ORIGIN": origin}):
                with self.assertRaises(HTTPException):
                    local_oauth_callback_url("google")

    def test_public_requests_keep_existing_public_path_and_cookie_policy(self):
        self.assertIsNone(local_oauth_start_redirect(request("api.blinkai.tw"), "google"))
        self.assertIsNone(local_oauth_start_redirect(request(forwarded="api.blinkai.tw"), "line"))
        self.assertEqual(os.environ["AUTH_COOKIE_SECURE"], "1")

    def test_routes_set_state_only_after_canonical_redirect(self):
        from app.api.routes import oauth

        noop = lambda *args, **kwargs: None
        router = oauth.create_oauth_router(oauth.OAuthRouteDependencies(
            noop, lambda req, provider: local_oauth_callback_url(provider), noop, noop, noop,
        ))
        for provider in ("google", "line"):
            endpoint = next(route.endpoint for route in router.routes
                            if route.path == f"/api/auth/{provider}/login")
            with patch.object(oauth, f"build_{provider}_authorization_url",
                              return_value="https://provider.invalid/authorize") as authorize:
                redirected = endpoint(request("127.0.0.1:8010", forwarded="localhost:3000"))
                self.assertEqual(redirected.status_code, 307)
                self.assertNotIn("set-cookie", redirected.headers)
                authorize.assert_not_called()
                response = endpoint(request())
                self.assertEqual(response.status_code, 302)
                self.assertEqual(authorize.call_args.kwargs["callback_url"],
                                 f"http://localhost:8010/api/auth/{provider}/callback")
                self.assertIn("Secure", response.headers["set-cookie"])


if __name__ == "__main__":
    unittest.main()
