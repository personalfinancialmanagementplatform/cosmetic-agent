"""Isolated middleware regression; no app composition, DB, or model calls."""
from __future__ import annotations

import ast
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.security.session_csrf import session_csrf_rejection


def isolated_client(trusted_origins):
    app = FastAPI()
    source = Path(__file__).resolve().parents[1] / "api/api_server.py"
    # Exercise the real middleware function without importing its composition
    # root, whose dependencies may initialize external service clients.
    tree = ast.parse(source.read_text())
    middleware = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                      and node.name == "reject_cross_site_session_requests")
    namespace = {
        "app": app, "Request": Request, "JSONResponse": JSONResponse,
        "SESSION_COOKIE_NAME": "test_session", "SESSION_TRUSTED_ORIGINS": trusted_origins,
        "session_csrf_rejection": session_csrf_rejection,
    }
    exec(compile(ast.Module(body=[middleware], type_ignores=[]), str(source), "exec"), namespace)

    @app.api_route("/api/checkin", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def checkin():
        return {"reached_test_endpoint": True}

    return TestClient(app)


class SessionCSRFTest(unittest.TestCase):
    def setUp(self):
        network = patch.object(socket, "create_connection", side_effect=AssertionError("network forbidden"))
        network.start()
        self.addCleanup(network.stop)

    def test_authenticated_local_checkin_requires_exact_deployment_allowlist(self):
        headers = {"origin": "http://localhost:3000", "sec-fetch-site": "same-origin",
                   "cookie": "test_session=synthetic"}
        with isolated_client({"https://www.blinkai.tw"}) as client:
            rejected = client.post("/api/checkin", headers=headers)
        self.assertEqual(rejected.status_code, 403)
        self.assertEqual(rejected.json()["code"], "session_origin_not_allowed")
        with isolated_client({"https://www.blinkai.tw", "http://localhost:3000"}) as client:
            allowed = client.post("/api/checkin", headers=headers)
        self.assertEqual(allowed.status_code, 200)

    def test_untrusted_origin_is_not_rescued_by_forged_proxy_headers(self):
        with isolated_client({"http://localhost:3000"}) as client:
            for origin in ("https://attacker.example", "null", "http://localhost:3001",
                           "http://localhost:3000.attacker.example", "http://127.0.0.1:3000"):
                response = client.post("/api/checkin", headers={
                    "cookie": "test_session=synthetic", "origin": origin,
                    "sec-fetch-site": "same-origin", "x-forwarded-host": "localhost:3000",
                    "x-forwarded-proto": "http",
                })
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("synthetic", response.text)
                self.assertEqual(response.headers["cache-control"], "no-store")

    def test_cross_site_metadata_is_still_rejected_for_trusted_origin(self):
        with isolated_client({"http://localhost:3000"}) as client:
            for method in ("POST", "PUT", "PATCH", "DELETE"):
                response = client.request(method, "/api/checkin", headers={
                    "cookie": "test_session=synthetic", "origin": "http://localhost:3000",
                    "sec-fetch-site": "cross-site",
                })
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["code"], "session_cross_site_request")

    def test_safe_methods_and_cookie_free_requests_reach_endpoint_auth_layer(self):
        with isolated_client({"http://localhost:3000"}) as client:
            self.assertEqual(client.get("/api/checkin", headers={
                "cookie": "test_session=synthetic", "origin": "https://attacker.example",
            }).status_code, 200)
            self.assertEqual(client.post("/api/checkin", headers={
                "origin": "https://attacker.example",
            }).status_code, 200)

    def test_existing_non_browser_request_behavior_is_preserved(self):
        self.assertIsNone(session_csrf_rejection(
            method="POST", has_session_cookie=True, origin="", fetch_site="",
            trusted_origins={"http://localhost:3000"},
        ))


if __name__ == "__main__":
    unittest.main()
