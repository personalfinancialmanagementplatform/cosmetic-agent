"""Behavior regressions using fake DB/model boundaries and temporary JSON only."""

from __future__ import annotations
import ast
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.routes.admin_mutations import create_admin_mutation_router
from app.repositories.product_review_files import (
    CatalogueSnapshot,
    ReviewStorageBusy,
    ReviewStorageError,
    persist_decision,
    read_decisions,
    review_file_lock,
)
from app.services.knowledge_errors import KnowledgeServiceUnavailable
from tools.agent.tracking.report_note_display import build_report_display_notes

ROOT = Path(__file__).resolve().parents[1]
IDENT = "00000000-0000-0000-0000-000000000001"


def admin_client():
    trace = SimpleNamespace(
        loop=None, calls=[], queries=[], account={"user_id": "owner"}
    )

    def worker(name):
        assert threading.get_ident() != trace.loop, "Blocking work ran on event loop"
        trace.calls.append(name)

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=()):
            worker("sql")
            trace.queries.append(query)

        def fetchone(self):
            return {"id": IDENT, "review_status": "published"}

    class Connection:
        def cursor(self):
            return Cursor()

        def commit(self):
            worker("commit")

    @contextmanager
    def connection():
        worker("connect")
        yield Connection()

    def auth(request):
        worker("auth")
        if request.headers.get("x-test-denied"):
            raise HTTPException(403, "Denied")
        return trace.account

    def update(*args, **kwargs):
        worker("product")
        return {"import_status": "not_requested"}

    app = FastAPI()

    @app.middleware("http")
    async def event_loop_thread(request, call_next):
        trace.loop = threading.get_ident()
        return await call_next(request)

    app.include_router(
        create_admin_mutation_router(
            require_admin=auth,
            postgres_connection=connection,
            update_product_review=update,
            log_event=lambda *a, **k: worker("log"),
            hash_user_id=lambda value: "fixture-hash",
            json_safe=lambda value: value,
        ),
        prefix="/api/admin",
    )
    return TestClient(app, raise_server_exceptions=False), trace


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PATCH", f"/users/{IDENT}/status", {"status": "suspended"}),
        ("PATCH", "/product-reviews/fixture", {"review_status": "excluded"}),
        (
            "PATCH",
            f"/daily-contents/{IDENT}",
            {"title": "New title", "display_priority": 5},
        ),
        (
            "POST",
            "/costs/pricing",
            {"category": "ai_model", "provider": "fixture", "usd_per_unit": 0},
        ),
    ],
)
def test_admin_sync_dependencies_run_off_loop(method, path, body):
    client, trace = admin_client()
    with client:
        response = client.request(method, "/api/admin" + path, json=body)
    assert response.status_code == 200, response.text
    assert trace.calls[0] == "auth"
    assert "sql" in trace.calls or "product" in trace.calls
    if path.endswith("/status"):
        assert any("UPDATE auth_sessions" in q for q in trace.queries)


@pytest.mark.parametrize("value", ["invalid", -1, 1001, True, None, 1.5])
def test_invalid_priority_never_reaches_database(value):
    client, trace = admin_client()
    with client:
        response = client.patch(
            f"/api/admin/daily-contents/{IDENT}", json={"display_priority": value}
        )
    assert response.status_code == 422
    assert trace.calls == ["auth"]


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", -1, True])
def test_invalid_prices_never_reach_database(value):
    client, trace = admin_client()
    with client:
        response = client.post(
            "/api/admin/costs/pricing",
            json={"category": "ai_model", "provider": "test", "usd_per_unit": value},
        )
    assert response.status_code == 422
    assert trace.calls == ["auth"]


def test_invalid_json_and_nonobject_and_raw_nan_have_serializable_errors():
    client, trace = admin_client()
    with client:
        for body, status in [
            ("bad-json", 400),
            ("[]", 422),
            ("null", 422),
            ('{"category":"ai_model","provider":"test","usd_per_unit":NaN}', 422),
        ]:
            response = client.post(
                "/api/admin/costs/pricing",
                content=body,
                headers={"content-type": "application/json"},
            )
            assert response.status_code == status, response.text
            response.json()
    assert set(trace.calls) == {"auth"}


def test_auth_and_self_suspension_and_idempotency_are_preserved():
    client, trace = admin_client()
    with client:
        response = client.post(
            "/api/admin/costs/pricing",
            content="bad-json",
            headers={"x-test-denied": "1"},
        )
        assert response.status_code == 403
        trace.account = {"user_id": IDENT}
        assert (
            client.patch(
                f"/api/admin/users/{IDENT}/status", json={"status": "suspended"}
            ).status_code
            == 400
        )
        response = client.patch(
            f"/api/admin/daily-contents/{IDENT}", json={"review_status": "published"}
        )
        assert response.status_code == 200
        assert response.headers["x-idempotent-replay"] == "true"
        assert not any("UPDATE daily_contents" in q for q in trace.queries)


def test_risk_empty_success_and_partial_failure_are_distinct():
    tree = ast.parse((ROOT / "tools/search/risk_rule_tool.py").read_text())
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RiskRuleTool"
    )
    ns = {"KnowledgeServiceUnavailable": KnowledgeServiceUnavailable}
    exec(
        compile(ast.Module(body=[cls], type_ignores=[]), "risk_rule_tool.py", "exec"),
        ns,
    )
    tool = object.__new__(ns["RiskRuleTool"])
    assert (
        tool.check_ingredient_risk(
            SimpleNamespace(run=lambda *a, **k: []), "fixture", "sensitive"
        )
        == []
    )

    def broken_rows():
        yield {"level": "high", "description": "fixture", "recommendation": "fixture"}
        raise RuntimeError("private database detail")

    with pytest.raises(KnowledgeServiceUnavailable) as error:
        tool.check_ingredient_risk(
            SimpleNamespace(run=lambda *a, **k: broken_rows()), "fixture", "sensitive"
        )
    assert error.value.error_code == "graph_search_unavailable"
    assert "private" not in str(error.value.payload())


def test_report_stops_after_one_failed_model_call():
    calls = []

    def chat(*args):
        calls.append(1)
        raise TimeoutError("fixture timeout")

    records = [
        {
            "record_id": str(i),
            "zone": "left_cheek",
            "issue": "acne",
            "note": "左邊有痘痘",
        }
        for i in range(25)
    ]
    assert build_report_display_notes(SimpleNamespace(chat=chat), records) == {}
    assert calls == [1]


def test_cache_reuses_unchanged_snapshot_but_returns_isolated_values(tmp_path):
    path = tmp_path / "catalogue.json"
    path.write_text("one")
    calls = []
    cache = CatalogueSnapshot()

    def build():
        calls.append(1)
        return [{"name": path.read_text(), "nested": []}]

    first = cache.get([path], build)
    first[0]["nested"].append("caller mutation")
    assert cache.get([path], build) == [{"name": "one", "nested": []}]
    assert len(calls) == 1
    path.write_text("two")
    assert cache.get([path], build)[0]["name"] == "two"
    assert len(calls) == 2


def test_corrupt_decisions_are_never_overwritten_and_failed_write_is_atomic(tmp_path):
    path = tmp_path / "decisions.json"
    path.write_text("{broken")
    with pytest.raises(ReviewStorageError):
        persist_decision(path, "one", {})
    assert path.read_text() == "{broken"
    path.write_text('{"old": {"status": "approved"}}')
    with pytest.raises(ValueError):
        persist_decision(path, "one", {"price": float("nan")})
    assert set(read_decisions(path)) == {"old"}
    assert list(tmp_path.glob("*.tmp")) == []


def test_lock_coordinates_a_separate_process_without_touching_services(tmp_path):
    path = tmp_path / "decisions.json"
    lock = path.with_suffix(".json.lock")
    module = ROOT / "app/repositories/product_review_files.py"
    child = """import importlib.util,sys
from pathlib import Path
spec=importlib.util.spec_from_file_location('files',sys.argv[1]);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
try:
 with m.review_file_lock(Path(sys.argv[2]),timeout=0): pass
except m.ReviewStorageBusy: sys.exit(23)
"""
    with review_file_lock(lock):
        result = subprocess.run(
            [sys.executable, "-I", "-c", child, str(module), str(lock)],
            timeout=3,
            capture_output=True,
        )
        assert result.returncode == 23, result.stderr.decode()
    persist_decision(path, "first", {"review_status": "excluded"})
    persist_decision(path, "second", {"review_status": "pending_review"})
    assert set(read_decisions(path)) == {"first", "second"}
