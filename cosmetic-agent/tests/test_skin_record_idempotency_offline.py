"""Only in-memory SQL doubles; never imports an API server or contacts a database."""
from __future__ import annotations
import copy
import socket
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.routes.skin_records import create_skin_record_router
from app.services.skin_record_service import SkinRecordService
from database.postgres.repositories import skin_record as repository
from tools.agent.tracking.skin_save_tool import save_skin_record
from agents.skin_tracking.persistence import prepare_pending_state
from agents.skin_tracking.state import SkinSession
from agents.skin_tracking.tracking_agent import SkinTrackingAgent
from core.skin_record_idempotency import SkinRecordRequestConflict

class SkinRecordIdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.areas, self.sql = {}, [], []
        self.fail_area = False
        self.lose_commit_response = False
        self.owner = str(uuid4())
        self.key = str(uuid4())
        self.payload = dict(recordDate="2026-12-06", region="額頭", conditions=["乾燥"],
                            severity=2, notes="fixture", user_id=self.owner, request_id=self.key)
        for target in ("socket.create_connection", "socket.socket.connect", "socket.socket.connect_ex"):
            mock = patch(target, side_effect=AssertionError("Network forbidden")); mock.start(); self.addCleanup(mock.stop)
        for name, replacement in (("postgres_connection", self.transaction), ("postgres_jsonb", lambda v:v)):
            mock = patch.object(repository, name, replacement); mock.start(); self.addCleanup(mock.stop)
        self.store = repository.PostgresSkinRecordStore()
        self.store.check_eligibility = lambda *_a, **_k: {}
        self.service = SkinRecordService(store_provider=lambda:self.store, save_record=save_skin_record,
            build_report=lambda **_:None, render_report_text=lambda _:"")
        app = FastAPI()
        app.include_router(create_skin_record_router(owner_resolver=lambda *_:self.owner, service=self.service))
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    @contextmanager
    def transaction(self):
        old_rows, old_areas = copy.deepcopy(self.rows), list(self.areas)
        try: yield self
        except BaseException:
            self.rows, self.areas = old_rows, old_areas
            raise
        # A lost commit acknowledgement must leave the committed row intact.
        if self.lose_commit_response:
            self.lose_commit_response = False
            raise TimeoutError("lost acknowledgement")

    def execute(self, sql, args):
        self.sql.append(sql)
        if "INSERT INTO skin_records (" in sql:
            self.assertIn("ON CONFLICT (id) DO NOTHING", sql)
            key, owner, concern, severity, started, data = args
            row = None
            if key not in self.rows:
                self.rows[key] = dict(owner=owner, record_data=copy.deepcopy(data))
                row = {"id":key}
            return SimpleNamespace(fetchone=lambda:row)
        if "INSERT INTO skin_record_areas" in sql:
            if self.fail_area: raise RuntimeError("area write failed")
            self.areas.append(args)
            return None
        if "SELECT record_data" in sql:
            key, owner = args
            row = self.rows.get(key)
            return SimpleNamespace(fetchone=lambda:row if row and row["owner"]==owner else None)
        raise AssertionError("Unexpected query")

    def post(self, **overrides):
        return self.client.post("/api/skin-records/frontend", json={**self.payload, **overrides})

    def test_capability_query_has_authenticated_owner_and_no_database_access(self):
        result=self.client.get("/api/skin-records?capabilities_only=true&user_id=untrusted")
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["user_id"],self.owner)
        self.assertTrue(result.json()["capabilities"]["idempotent_create"])
        self.assertEqual(self.sql,[])
        self.store=object()
        result=self.client.get("/api/skin-records?capabilities_only=true")
        self.assertFalse(result.json()["capabilities"]["idempotent_create"])
        self.assertEqual(self.sql,[])

    def test_same_request_returns_same_id_and_one_area(self):
        first, second = self.post(), self.post()
        self.assertEqual((first.status_code,second.status_code),(200,200))
        self.assertEqual(first.json()["record_id"],second.json()["record_id"])
        self.assertEqual(second.json()["request_id"],self.key)
        self.assertEqual((len(self.rows),len(self.areas)),(1,1))

    def test_commit_response_lost_then_retry_does_not_duplicate(self):
        self.lose_commit_response=True
        self.assertEqual(self.post().status_code,500)
        self.assertEqual(len(self.rows),1)
        self.assertEqual(self.post().status_code,200)
        self.assertEqual((len(self.rows),len(self.areas)),(1,1))

    def test_partial_transaction_rolls_back_then_retry_succeeds(self):
        self.fail_area=True
        self.assertEqual(self.post().status_code,500)
        self.assertEqual(len(self.rows),0)
        self.fail_area=False
        self.assertEqual(self.post().status_code,200)
        self.assertEqual((len(self.rows),len(self.areas)),(1,1))

    def test_reused_key_with_different_subregion_or_payload_is_409(self):
        self.assertEqual(self.post().status_code,200)
        for change in ({"region":"鼻翼"},{"severity":3},{"notes":"different"},{"recordDate":"2026-12-05"}):
            self.assertEqual(self.post(**change).status_code,409)
        self.assertEqual(len(self.rows),1)

    def test_different_key_and_owner_are_independent(self):
        first=self.post().json()["record_id"]
        self.assertNotEqual(self.post(request_id=str(uuid4())).json()["record_id"],first)
        self.owner=str(uuid4())
        self.assertNotEqual(self.post(user_id=self.owner).json()["record_id"],first)
        self.assertEqual(len(self.rows),3)

    def test_bad_key_and_changed_login_never_write(self):
        self.assertEqual(self.post(request_id="invalid").status_code,422)
        self.assertEqual(self.post(user_id=str(uuid4())).status_code,403)
        self.assertEqual(len(self.rows),0)

    def test_legacy_store_rejects_keyed_writes_before_creation(self):
        self.store=SimpleNamespace(create=lambda *_:self.fail("must not write"))
        self.assertEqual(self.post().status_code,503)

    def test_unkeyed_existing_clients_still_create_independent_records(self):
        a,b=self.post(request_id=None), self.post(request_id=None)
        self.assertEqual((a.status_code,b.status_code),(200,200))
        self.assertNotEqual(a.json()["record_id"],b.json()["record_id"])

    def test_post_save_eligibility_failure_is_safe_to_retry(self):
        def fail(*_a,**_k): raise TimeoutError("post save read")
        self.store.check_eligibility=fail
        self.assertEqual(self.post().status_code,500)
        self.store.check_eligibility=lambda *_a,**_k:{}
        self.assertEqual(self.post().status_code,200)
        self.assertEqual((len(self.rows),len(self.areas)),(1,1))

    def test_tracking_confirmed_record_reuses_key_and_rejects_changed_content(self):
        state = prepare_pending_state({"phase": "confirm", "pending_action": "create", "drafts": [
            {"intent": "create", "issue": "dryness", "zone": "left_cheek", "severity": 2},
        ]})
        agent = SkinTrackingAgent(None, self.store)
        first = agent._execute_confirmed(SkinSession.from_dict(state), self.owner)
        second = agent._execute_confirmed(SkinSession.from_dict(state), self.owner)
        self.assertEqual(first["records"][0]["record_id"], second["records"][0]["record_id"])
        self.assertEqual((len(self.rows), len(self.areas)), (1, 1))
        changed = copy.deepcopy(state)
        changed["drafts"][0]["severity"] = 3
        with self.assertRaises(SkinRecordRequestConflict):
            agent._execute_confirmed(SkinSession.from_dict(changed), self.owner)
        self.assertEqual(len(self.rows), 1)

if __name__ == "__main__": unittest.main()
