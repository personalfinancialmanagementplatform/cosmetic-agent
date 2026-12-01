"""Synthetic filesystem-only deployment precheck tests; no real config or services."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("deployment_precheck", Path(__file__).with_name("check-deployment-config.py"))
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


def ingress():
    return {"tunnel": "PRIVATE_TUNNEL_DO_NOT_PRINT", "credentials-file": "/PRIVATE_CREDENTIAL_PATH",
        "ingress": [
            {"hostname": "api.blinkai.tw", "path": "^/api/skin-photo/?$", "service": CHECK.FRONTEND},
            {"hostname": "api.blinkai.tw", "service": CHECK.BACKEND},
            {"hostname": "www.blinkai.tw", "service": CHECK.FRONTEND},
            {"hostname": "blinkai.tw", "service": CHECK.FRONTEND},
            {"service": "http_status:404"},
        ]}


def fixture(root):
    files = {
        ".env": "NOT_CANONICAL_SECRET=value",
        "cosmetic-agent/.env": "DO_NOT_READ_SECRET=value",
        "frontend/app/knowledge-map/page.tsx": "synthetic page",
        "frontend/lib/knowledge-demo.ts": "synthetic adapter",
        "frontend/public/knowledge-demo/bundle.json": "{}",
        "frontend/public/knowledge-demo/candidate-preview.html": "synthetic preview",
        "frontend/app/api/skin-photo/route.ts": "synthetic photo route",
        "frontend/lib/photo-origin-policy.ts": "synthetic policy",
        "frontend/.next/BUILD_ID": "synthetic-build",
        "frontend/.next/routes-manifest.json": json.dumps({"rewrites": {"afterFiles": [{"source": "/api/:path*", "destination": CHECK.BACKEND + "/api/:path*"}]}}),
        "frontend/.next/server/app-paths-manifest.json": json.dumps({"/knowledge-map/page": "app/knowledge-map/page.js", "/api/skin-photo/route": "app/api/skin-photo/route.js"}),
        "frontend/.next/server/app/knowledge-map/page.js": "synthetic compiled page",
        "frontend/.next/server/app/api/skin-photo/route.js": "synthetic compiled gateway",
        "actual-ingress.json": json.dumps(ingress()),
    }
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


class DeploymentPrecheckTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            trap = patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            trap.start()
            self.addCleanup(trap.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        fixture(self.root)
        original_open = Path.open
        def guarded_open(path, *args, **kwargs):
            if path.name == ".env":
                raise AssertionError("reading env contents forbidden")
            return original_open(path, *args, **kwargs)
        trap = patch.object(Path, "open", guarded_open)
        trap.start()
        self.addCleanup(trap.stop)

    def report(self, path="actual-ingress.json", dist=".next", expected="synthetic-build"):
        return CHECK.inspect(self.root, self.root / path if path else None, dist, expected)

    def test_valid_static_config_never_claims_live_or_exposes_credentials(self):
        report = self.report()
        self.assertEqual(report["status"], "static_checks_passed_live_unverified")
        self.assertFalse(report["live_ready"])
        self.assertFalse(report["env_values_read"])
        self.assertNotIn("PRIVATE_", json.dumps(report))
        self.assertNotIn("DO_NOT_READ", json.dumps(report))

    def test_missing_actual_ingress_or_example_remains_blocked(self):
        self.assertIn("actual_ingress_supplied", self.report(path=None)["blocked"])
        (self.root / "photo-ingress.example.json").write_text(json.dumps(ingress()))
        self.assertIn("ingress_is_actual_not_example", self.report("photo-ingress.example.json")["blocked"])

    def test_catch_all_first_wrong_target_and_wildcard_shadow_are_rejected(self):
        cases = [deepcopy(ingress()) for _ in range(3)]
        cases[0]["ingress"][0], cases[0]["ingress"][1] = cases[0]["ingress"][1], cases[0]["ingress"][0]
        cases[1]["ingress"][0]["service"] = CHECK.BACKEND
        cases[2]["ingress"].insert(0, {"hostname": "*.blinkai.tw", "service": CHECK.BACKEND})
        for document in cases:
            with self.subTest(document=cases.index(document)):
                self.assertFalse(all(CHECK.ingress_checks(document).values()))

    def test_unknown_earlier_regex_is_not_executed_or_assumed_safe(self):
        document = ingress()
        document["ingress"].insert(0, {"hostname": "api.blinkai.tw", "path": "(a+)+$", "service": CHECK.BACKEND})
        self.assertFalse(CHECK.ingress_checks(document)["photo_before_any_matching_api_rule"])

    def test_root_env_is_not_a_substitute_for_canonical_backend_env(self):
        (self.root / "cosmetic-agent/.env").unlink()
        self.assertIn("canonical_backend_env_exists", self.report()["blocked"])

    def test_missing_artifact_wrong_build_and_unsafe_dist_block(self):
        self.assertIn("build_id_matches_expected", self.report(expected="different-build")["blocked"])
        self.assertIn("expected_build_id_supplied", self.report(expected=None)["blocked"])
        self.assertIn("safe_dist_directory", self.report(dist="../elsewhere")["blocked"])
        (self.root / "frontend/.next/server/app/api/skin-photo/route.js").unlink()
        self.assertIn("built_photo_gateway_exists", self.report()["blocked"])

    def test_invalid_or_oversized_config_does_not_echo_source_lines(self):
        for content in ("PRIVATE_SECRET: [invalid", "PRIVATE_SECRET" * CHECK.MAX_CONFIG_BYTES):
            (self.root / "actual-ingress.json").write_text(content)
            report = self.report()
            self.assertIn("ingress_readable_supported_document", report["blocked"])
            self.assertNotIn("PRIVATE_SECRET", json.dumps(report))


if __name__ == "__main__":
    unittest.main()
