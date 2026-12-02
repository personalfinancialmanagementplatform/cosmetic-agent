"""Exercise shared member/guest ownership resolution without composing the app."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Request


def identity_resolver(authenticate, verify_guest):
    source = Path(__file__).resolve().parents[1] / "api/api_server.py"
    tree = ast.parse(source.read_text())
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in {"_chat_user_id", "_current_skin_user_id"}]
    if len(functions) != 2:
        raise AssertionError("Expected both current ownership functions")
    namespace = {
        "os": os, "Request": Request, "HTTPException": HTTPException,
        "SESSION_COOKIE_NAME": "member", "_GUEST_COOKIE_NAME": "guest",
        "_require_auth_session": authenticate,
        "_guest_signer": lambda: SimpleNamespace(verify=verify_guest),
    }
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
    return namespace


def request(cookie=""):
    return Request({"type": "http", "method": "POST", "path": "/api/skin-records",
                    "query_string": b"user_id=another-member",
                    "headers": [(b"cookie", cookie.encode())] if cookie else []})


class MemberIdentityTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"ENABLE_TEST_MOCKS": "0"})
        env.start()
        self.addCleanup(env.stop)
        network = patch.object(socket, "create_connection", side_effect=AssertionError("Network forbidden"))
        network.start()
        self.addCleanup(network.stop)

    def test_member_identity_overrides_body_and_query_user_ids(self):
        def no_guest(_token):
            raise AssertionError("Member session must not fall back to a guest")

        namespace = identity_resolver(lambda _request: {"user_id": "authenticated-member"}, no_guest)
        for name in ("_chat_user_id", "_current_skin_user_id"):
            self.assertEqual(namespace[name](request("member=synthetic"), "another-member"),
                             "authenticated-member")

    def test_missing_session_cannot_authorize_from_proposed_user_id(self):
        namespace = identity_resolver(lambda _request: None, lambda _token: None)
        for name in ("_chat_user_id", "_current_skin_user_id"):
            with self.assertRaises(HTTPException) as caught:
                namespace[name](request(), "another-member")
            self.assertEqual(caught.exception.status_code, 401)

    def test_invalid_member_session_does_not_downgrade_to_guest(self):
        def invalid(_request):
            raise HTTPException(status_code=401, detail="Session expired")

        def no_guest(_token):
            raise AssertionError("Expired member must not silently become a guest")

        namespace = identity_resolver(invalid, no_guest)
        with self.assertRaises(HTTPException) as caught:
            namespace["_chat_user_id"](request("member=expired; guest=synthetic"), "another-member")
        self.assertEqual(caught.exception.status_code, 401)

    def test_guest_identity_comes_only_from_verified_cookie(self):
        namespace = identity_resolver(lambda _request: None,
                                      lambda token: "verified-guest" if token == "signed" else None)
        self.assertEqual(namespace["_chat_user_id"](request("guest=signed"), "another-member"),
                         "verified-guest")
        with self.assertRaises(HTTPException):
            namespace["_chat_user_id"](request("guest=forged"), "another-member")


if __name__ == "__main__":
    unittest.main()
