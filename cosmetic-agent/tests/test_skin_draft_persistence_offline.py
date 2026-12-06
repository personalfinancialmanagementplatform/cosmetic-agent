"""Isolated owner, restart, lease and confirmed-write tests; no external services."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from agents.skin_tracking.fastapi_integration import resolve_skin_tracking_user_id
from agents.skin_tracking.http_api import create_router
from agents.skin_tracking.persistence import prepare_pending_state, persistent_root_skin, restore_root_skin, clear_root_skin
from agents.skin_tracking.service import SkinTrackingService
from agents.skin_tracking.session_store import RedisSkinSessionStore, SkinSessionUnavailable
from agents.skin_tracking.state import SkinSession
from agents.skin_tracking.tracking_agent import SkinTrackingAgent
from agents.root.profile_context import ProfileContextMixin
from core.skin_record_idempotency import SkinRecordIdempotencyUnavailable


class FakeLock:
    def __init__(self, client, key):
        self.client, self.key = client, key
        self.local = SimpleNamespace(token=b"fixture-lock")

    def acquire(self):
        self.client.values[self.key] = self.local.token
        return True

    def release(self):
        if self.client.values.get(self.key) == self.local.token:
            self.client.values.pop(self.key)


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.fail = False

    def lock(self, name, **_kwargs):
        return FakeLock(self, name)

    def get(self, key):
        if self.fail:
            raise RuntimeError("private service error")
        return self.values.get(key)

    def eval(self, script, _count, key, lock_key, token, *args):
        if self.fail:
            raise RuntimeError("private service error")
        if self.values.get(lock_key) != token:
            return 0
        if "redis.call('DEL'" in script:
            self.values.pop(key, None)
        else:
            self.values[key] = args[0]
        return 1


def test_default_header_cannot_choose_another_user():
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": [(b"x-user-id", b"someone-else")]})
    with pytest.raises(HTTPException) as error:
        resolve_skin_tracking_user_id(request)
    assert error.value.status_code == 401


def test_general_model_profile_excludes_identity_and_personal_dates():
    received = []
    root = ProfileContextMixin()
    root.basic_profile = {"name": "fixture", "email": "fixture@example.invalid",
        "birthday": "2000-01-01", "periodStartDate": "2026-01-01",
        "skinType": "dry", "allergens": ["fragrance"], "customerType": "price_sensitive", "wellnessStatus": "fixture-wellness"}
    root.profile_bridge = SimpleNamespace(build_prompt_context=lambda profile: received.append(profile) or "skin context")
    root.user_analysis_bridge = SimpleNamespace(build_prompt_context=lambda _: "")
    root.user_analysis_context = {}
    root.memory = SimpleNamespace(to_summary=lambda: "")
    assert root._profile_summary_for_prompt() == "skin context"
    assert received == [{"skinType": "dry", "allergens": ["fragrance"], "customerType": "price_sensitive", "wellnessStatus": "fixture-wellness"}]


def test_restart_owner_isolation_and_copy_isolation():
    redis = FakeRedis()
    first = RedisSkinSessionStore(redis)
    with first.guard("conversation", "owner-a"):
        first.put("conversation", "owner-a", {"phase": "collect", "draft": {"issue": "dryness"}}, {"done": False})
    second = RedisSkinSessionStore(redis)
    assert second.get("conversation", "owner-b") is None
    restored = second.get("conversation", "owner-a")
    assert restored.state["draft"]["issue"] == "dryness"
    restored.state["draft"]["issue"] = "redness"
    assert second.get("conversation", "owner-a").state["draft"]["issue"] == "dryness"


def test_lost_lease_prevents_stale_write():
    redis = FakeRedis()
    store = RedisSkinSessionStore(redis)
    with store.guard("conversation", "owner"):
        redis.values[store.key("conversation", "owner") + ":lock"] = b"another-owner"
        with pytest.raises(SkinSessionUnavailable):
            store.put("conversation", "owner", {"phase": "collect"}, {})
    assert store.get("conversation", "owner") is None


def test_redis_adapter_lua_fences_stale_owners():
    import fakeredis
    client = fakeredis.FakeRedis(decode_responses=True)
    store = RedisSkinSessionStore(client)
    with store.guard("conversation", "owner"):
        store.put("conversation", "owner", {"phase": "collect"}, {"done": False})
        client.set(store.key("conversation", "owner") + ":lock", "new-owner")
        with pytest.raises(SkinSessionUnavailable):
            store.put("conversation", "owner", {"phase": "incorrect"}, {"done": False})
    assert store.get("conversation", "owner").state["phase"] == "collect"


def test_redis_ttl_and_expired_draft():
    import fakeredis
    client = fakeredis.FakeRedis(decode_responses=True)
    store = RedisSkinSessionStore(client, ttl_seconds=30)
    with store.guard("conversation", "owner"):
        store.put("conversation", "owner", {"phase": "collect"}, {"done": False})
    key = store.key("conversation", "owner")
    assert 0 < client.ttl(key) <= 30
    client.delete(key)  # simulate Redis expiry without waiting
    assert store.get("conversation", "owner") is None


def test_redis_failure_never_looks_like_empty_draft():
    redis = FakeRedis()
    redis.fail = True
    with pytest.raises(SkinSessionUnavailable, match="skin session unavailable"):
        RedisSkinSessionStore(redis).get("conversation", "owner")


def test_session_outage_returns_503_without_exposing_service_error():
    class Service:
        def get_session(self, *args):
            raise SkinSessionUnavailable("private diagnostic")
        def send(self, *args):
            raise SkinSessionUnavailable("private diagnostic")
    app = FastAPI()
    app.include_router(create_router(lambda: "owner", lambda: Service(), lambda: None))
    client = TestClient(app)
    responses = [client.get("/api/skin-tracking/sessions/fixture"),
                 client.post("/api/skin-tracking/message", json={"session_id": "fixture", "message": "hi"})]
    assert all(response.status_code == 503 for response in responses)
    assert all("private diagnostic" not in response.text for response in responses)


def test_same_confirmed_batch_uses_stable_distinct_operation_ids():
    writes = []
    class Store:
        supports_idempotent_create = True
        def create(self, user_id, rec):
            writes.append((user_id, deepcopy(rec)))
            return rec["_idempotency"]["request_id"]
        def check_eligibility(self, *args, **kwargs):
            return {}
    agent = SkinTrackingAgent(None, Store())
    data = prepare_pending_state({"phase": "confirm", "pending_action": "create", "drafts": [
        {"intent": "create", "issue": "dryness", "zone": "left_cheek", "severity": 2},
        {"intent": "create", "issue": "dryness", "zone": "right_cheek", "severity": 2},
    ]})
    for _ in range(2):
        agent._execute_confirmed(SkinSession.from_dict(data), "owner")
    assert writes[0][1]["_idempotency"] == writes[2][1]["_idempotency"]
    assert writes[1][1]["_idempotency"] == writes[3][1]["_idempotency"]
    assert writes[0][1]["_idempotency"]["request_id"] != writes[1][1]["_idempotency"]["request_id"]


def test_keyed_write_fails_closed_when_store_cannot_guarantee_idempotence():
    agent = SkinTrackingAgent(None, SimpleNamespace(create=lambda *_: pytest.fail("must not write")))
    data = prepare_pending_state({"phase": "confirm", "pending_action": "create", "drafts": [
        {"intent": "create", "issue": "dryness", "zone": "left_cheek", "severity": 2},
    ]})
    with pytest.raises(SkinRecordIdempotencyUnavailable):
        agent._execute_confirmed(SkinSession.from_dict(data), "owner")


def test_service_persists_before_confirmation_and_replays_receipt():
    redis = FakeRedis()
    store = RedisSkinSessionStore(redis)
    calls = []
    class Agent:
        def handle(self, message, *, user_id, session):
            calls.append((message, deepcopy(session)))
            if session is None:
                return {"reply": "confirm?", "stage": "confirm", "done": False,
                        "session": {"phase": "confirm", "pending_action": "create", "drafts": []}}
            assert session["confirmation_key"] and session["confirmation_date"]
            return {"reply": "saved", "stage": "done", "done": True, "records": [{"record_id": "fixture"}]}
    first = SkinTrackingService(Agent(), store)
    first.send("owner-a", "conversation", "start")
    second = SkinTrackingService(Agent(), RedisSkinSessionStore(redis))
    assert second.get_session("owner-b", "conversation") is None
    assert second.send("owner-a", "conversation", "確認")["done"] is True
    assert second.send("owner-a", "conversation", "確認")["data"]["records"][0]["record_id"] == "fixture"
    assert len(calls) == 2


def test_lost_write_acknowledgement_retry_after_restart_has_one_record():
    class Database:
        supports_idempotent_create = True
        def __init__(self):
            self.rows, self.lose_ack = {}, True
        def create(self, user_id, rec):
            key = (user_id, rec["_idempotency"]["request_id"])
            self.rows.setdefault(key, deepcopy(rec))
            if self.lose_ack:
                self.lose_ack = False
                raise TimeoutError("simulated lost acknowledgement")
            return key[1]
        def check_eligibility(self, *args, **kwargs):
            return {}
    client, database = FakeRedis(), Database()
    store = RedisSkinSessionStore(client)
    state = prepare_pending_state({"phase": "confirm", "pending_action": "create", "drafts": [
        {"intent": "create", "issue": "dryness", "zone": "left_cheek", "severity": 2},
    ]})
    with store.guard("conversation", "owner"):
        store.put("conversation", "owner", state, {"done": False})
    service = SkinTrackingService(SkinTrackingAgent(None, database), store)
    with pytest.raises(TimeoutError):
        service.send("owner", "conversation", "確認")
    restarted = SkinTrackingService(SkinTrackingAgent(None, database), RedisSkinSessionStore(client))
    result = restarted.send("owner", "conversation", "確認")
    assert result["done"] is True
    assert len(database.rows) == 1


def test_root_restores_and_cancels_only_authenticated_owners_draft():
    client = FakeRedis()
    store = RedisSkinSessionStore(client)
    def root(owner):
        return SimpleNamespace(user_id=owner, conversation_id="same", state=SimpleNamespace(
            skin_session=None, is_waiting_skin_tracking=False, active_flow="auto"))
    @persistent_root_skin
    def handle(self, message, action=None):
        self.state.skin_session = {"phase": "collect", "draft": {"issue": message}}
        return {"reply": "fixture", "stage": "skin_tracking_collect"}
    with patch("agents.skin_tracking.persistence.runtime_session_store", return_value=store):
        a, b = root("owner-a"), root("owner-b")
        handle(a, "dryness")
        restore_root_skin(b)
        assert b.state.skin_session is None
        restarted = root("owner-a")
        restore_root_skin(restarted)
        assert restarted.state.skin_session["draft"]["issue"] == "dryness"
        clear_root_skin(b)
        assert store.get("root:same", "owner-a") is not None
        clear_root_skin(restarted)
        assert store.get("root:same", "owner-a") is None


def test_root_rejects_mismatched_memory_identity():
    store = RedisSkinSessionStore(FakeRedis())
    root = SimpleNamespace(user_id="owner-a", memory=SimpleNamespace(user_id="owner-b"),
                           conversation_id="c", state=SimpleNamespace())
    with patch("agents.skin_tracking.persistence.runtime_session_store", return_value=store):
        with pytest.raises(SkinSessionUnavailable, match="identity mismatch"):
            restore_root_skin(root)


def test_existing_root_confirmation_is_persisted_before_write():
    client, root = FakeRedis(), SimpleNamespace(user_id="owner", conversation_id="c", state=SimpleNamespace(
        skin_session={"phase": "confirm", "pending_action": "create"},
        is_waiting_skin_tracking=True, active_flow="skin_record"))
    store = RedisSkinSessionStore(client)
    @persistent_root_skin
    def handle(self, message, action=None):
        entry = store.get("root:c", "owner")
        assert entry.state["confirmation_key"] == self.state.skin_session["confirmation_key"]
        raise TimeoutError("simulated interrupted write")
    with patch("agents.skin_tracking.persistence.runtime_session_store", return_value=store):
        with pytest.raises(TimeoutError):
            handle(root, "確認")
    assert store.get("root:c", "owner").state["confirmation_key"]


def test_root_confirmation_receipt_replays_after_restart_without_writing():
    store = RedisSkinSessionStore(FakeRedis())
    with store.guard("root:c", "owner"):
        store.put("root:c", "owner", {}, {"_completed": True, "reply": "saved", "stage": "skin_tracking_done"})
    root = SimpleNamespace(user_id="owner", conversation_id="c", state=SimpleNamespace(
        skin_session=None, is_waiting_skin_tracking=False, active_flow="auto"))
    @persistent_root_skin
    def handler(self, message, action=None):
        pytest.fail("completed write must not run again")
    with patch("agents.skin_tracking.persistence.runtime_session_store", return_value=store):
        restore_root_skin(root)
        assert root.state.is_waiting_skin_tracking is True
        assert handler(root, "confirm_yes")["reply"] == "saved"
        assert root.state.is_waiting_skin_tracking is False


def test_parallel_confirmations_execute_handler_once():
    import fakeredis
    client = fakeredis.FakeRedis(decode_responses=True)
    store = RedisSkinSessionStore(client)
    with store.guard("conversation", "owner"):
        store.put("conversation", "owner", prepare_pending_state(
            {"phase": "confirm", "pending_action": "create", "drafts": []}), {"done": False})
    entered, release = Event(), Event()
    calls = []
    class Agent:
        def handle(self, message, *, user_id, session):
            calls.append(message)
            entered.set()
            assert release.wait(2)
            return {"reply": "saved", "stage": "done", "done": True, "records": []}
    service = SkinTrackingService(Agent(), store)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(service.send, "owner", "conversation", "確認")
        assert entered.wait(2)
        second = pool.submit(service.send, "owner", "conversation", "確認")
        release.set()
        assert first.result(timeout=3) == second.result(timeout=3)
    assert len(calls) == 1
