#!/usr/bin/env python3
"""Read-only deployment precheck; never sources .env, builds, connects or starts services.

Only an explicitly supplied --ingress path is inspected. Example ingress files
cannot certify deployment configuration. Exit 0 means static checks passed,
never live readiness; exit 2 means missing/blocked evidence.

Historical knowledge_frontend_build.py targets a dated Linux release and is
not the current Mac build/deployment entry point. Do not run it for this check.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MAX_CONFIG_BYTES = 256 * 1024
PHOTO_PATHS = {"^/api/skin-photo/?$", "^/api/skin-photo(/)?$"}
FRONTEND = "http://127.0.0.1:3000"
BACKEND = "http://127.0.0.1:8010"


def read_document(path: Path, *, allow_yaml: bool = True) -> dict[str, Any]:
    with path.open("rb") as handle:
        raw = handle.read(MAX_CONFIG_BYTES + 1)
    if len(raw) > MAX_CONFIG_BYTES:
        raise ValueError("configuration exceeds size cap")
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError):
        if not allow_yaml:
            raise ValueError("build manifest must be JSON") from None
        # PyYAML is already pinned by backend requirements-full.lock. No install
        # or fallback to an unsafe regex/YAML parser is performed here.
        import yaml
        value = yaml.safe_load(raw)
    if not isinstance(value, dict):
        raise ValueError("configuration must be an object")
    return value


def ingress_checks(document: dict[str, Any]) -> dict[str, bool]:
    rules = document.get("ingress")
    if not isinstance(rules, list) or not 1 <= len(rules) <= 100 or not all(isinstance(rule, dict) for rule in rules):
        return {"ingress_shape": False}

    def matches(rule: dict[str, Any], hostname: str) -> bool:
        host = rule.get("hostname")
        return host is None or isinstance(host, str) and fnmatch.fnmatchcase(hostname, host.lower())

    api_rules = [(index, rule) for index, rule in enumerate(rules) if matches(rule, "api.blinkai.tw")]
    photo = next(((index, rule) for index, rule in api_rules
                  if rule.get("hostname") == "api.blinkai.tw" and rule.get("path") in PHOTO_PATHS), None)
    catch_all = next(((index, rule) for index, rule in api_rules if not rule.get("path")), None)
    # Arbitrary regex rules before the specific photo rule are not executed or
    # guessed at: they require manual review because they could shadow it.
    checks = {
        "photo_exact_path_to_frontend": photo is not None and photo[1].get("service") == FRONTEND,
        "photo_before_any_matching_api_rule": photo is not None and api_rules[0][0] == photo[0],
        "api_catch_all_to_backend": catch_all is not None and catch_all[1].get("hostname") == "api.blinkai.tw" and catch_all[1].get("service") == BACKEND,
        "photo_before_api_catch_all": photo is not None and catch_all is not None and photo[0] < catch_all[0],
        "terminal_404_catch_all": not rules[-1].get("hostname") and not rules[-1].get("path") and rules[-1].get("service") == "http_status:404",
    }
    for hostname, key in (("www.blinkai.tw", "www_to_frontend"), ("blinkai.tw", "apex_to_frontend")):
        first = next((rule for rule in rules if matches(rule, hostname)), None)
        checks[key] = first is not None and not first.get("path") and first.get("service") == FRONTEND
    return checks


def inspect(root: Path, ingress: Path | None, dist_name: str, expected_build_id: str | None) -> dict[str, Any]:
    checks: dict[str, bool] = {}
    # Only existence; never read, parse, source or echo credential-bearing .env.
    checks["canonical_backend_env_exists"] = (root / "cosmetic-agent/.env").is_file()
    for relative, key in (
        ("frontend/app/knowledge-map/page.tsx", "demo_page_source_exists"),
        ("frontend/lib/knowledge-demo.ts", "demo_adapter_source_exists"),
        ("frontend/public/knowledge-demo/bundle.json", "demo_bundle_exists"),
        ("frontend/public/knowledge-demo/candidate-preview.html", "demo_candidate_preview_exists"),
        ("frontend/app/api/skin-photo/route.ts", "photo_gateway_source_exists"),
        ("frontend/lib/photo-origin-policy.ts", "photo_origin_policy_source_exists"),
    ):
        checks[key] = (root / relative).is_file()
    checks["actual_ingress_supplied"] = ingress is not None
    if ingress is not None:
        try:
            is_example = "example" in ingress.name.casefold() or ingress.resolve() == (root / "ops/runtime/photo-ingress.example.yml").resolve()
            checks["ingress_is_actual_not_example"] = not is_example
            checks.update(ingress_checks(read_document(ingress)))
        except Exception:
            # Parser errors can echo credential-bearing source lines. Report no
            # exception strings, input contents, tunnel IDs or credential paths.
            checks["ingress_readable_supported_document"] = False
    checks["safe_dist_directory"] = bool(re.fullmatch(r"\.next(?:-[A-Za-z0-9][A-Za-z0-9_-]*)?", dist_name))
    checks["expected_build_id_supplied"] = bool(expected_build_id)
    if checks["safe_dist_directory"]:
        dist = root / "frontend" / dist_name
        checks["dist_not_symlink"] = not dist.is_symlink()
        if checks["dist_not_symlink"]:
            try:
                with (dist / "BUILD_ID").open() as handle:
                    build_id = handle.read(4097).strip()
                checks["build_id_matches_expected"] = bool(expected_build_id) and build_id == expected_build_id
                manifest = read_document(dist / "routes-manifest.json", allow_yaml=False)
                rewrites = manifest.get("rewrites", [])
                if isinstance(rewrites, dict):
                    rewrites = [row for group in rewrites.values() for row in group]
                checks["built_api_rewrite_to_mac_backend"] = any(row.get("source") == "/api/:path*" and row.get("destination") == BACKEND + "/api/:path*" for row in rewrites)
                paths = read_document(dist / "server/app-paths-manifest.json", allow_yaml=False)
                for route, key in (("/knowledge-map/page", "built_knowledge_page_exists"), ("/api/skin-photo/route", "built_photo_gateway_exists")):
                    target = paths.get(route)
                    resolved = (dist / "server" / target).resolve() if isinstance(target, str) else None
                    checks[key] = bool(resolved and resolved.is_relative_to((dist / "server").resolve()) and resolved.is_file())
            except Exception:
                checks["complete_build_manifests_available"] = False
    return {
        "mode": "read-only-static-precheck", "status": "static_checks_passed_live_unverified" if all(checks.values()) else "blocked",
        "live_ready": False, "network_requests": 0, "services_started": 0, "env_values_read": False,
        "checks": checks, "blocked": [key for key, passed in checks.items() if not passed],
        "limitations": ["Actual ingress activation, Cloudflare Access/WAF, release/source alignment and public 403 remain unverified.",
                        "Build artifacts existing does not prove demo assets match that build or that the site is serving it.",
                        "knowledge_frontend_build.py is a historical Linux/dedicated-release helper; do not use it for the current Mac release.",
                        "This tool never runs start-mac-production.sh, which probes model health and starts backend/Redis."],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ingress", type=Path, help="explicit local deployment ingress configuration; no discovery")
    parser.add_argument("--dist-dir", default=".next")
    parser.add_argument("--expected-build-id")
    args = parser.parse_args()
    report = inspect(ROOT, args.ingress, args.dist_dir, args.expected_build_id)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "static_checks_passed_live_unverified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
