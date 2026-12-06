"""Skin drafts: in-memory test adapter and Redis runtime persistence.

Redis keeps drafts across backend restarts for the configured TTL. It does not
promise survival of Redis data loss. A configured Redis failure never silently
falls back to an empty in-memory session.
"""
from __future__ import annotations
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, asdict
from datetime import date, datetime
from functools import lru_cache
import hashlib
import json
import os
from threading import RLock, local
from time import time


class SkinSessionUnavailable(RuntimeError):
    code = "skin_session_unavailable"


@dataclass
class SessionEntry:
    user_id: str
    state: dict
    last_response: dict
    updated_at: float


class SkinSessionStore:
    """Explicit in-memory adapter for tests / unconfigured development."""
    persistent = False

    def __init__(self, ttl_seconds: int = 3600):
        self.ttl_seconds = ttl_seconds
        self._items = {}
        self._lock = RLock()

    @contextmanager
    def guard(self, session_id, user_id):
        with self._lock:
            yield

    def get(self, session_id, user_id):
        with self._lock:
            key = (user_id, session_id)
            entry = self._items.get(key)
            if entry and time() - entry.updated_at > self.ttl_seconds:
                self._items.pop(key, None)
                return None
            return deepcopy(entry)

    def put(self, session_id, user_id, state, last_response):
        with self._lock:
            self._items[(user_id, session_id)] = SessionEntry(
                user_id, deepcopy(state), deepcopy(last_response), time())

    def delete(self, session_id, user_id):
        with self._lock:
            self._items.pop((user_id, session_id), None)


class RedisSkinSessionStore(SkinSessionStore):
    persistent = True

    def __init__(self, client, ttl_seconds=3600, prefix="blink:skin-draft:v1:"):
        if type(ttl_seconds) is not int or ttl_seconds < 1:
            raise ValueError("invalid session TTL")
        self.client, self.ttl_seconds, self.prefix = client, ttl_seconds, prefix
        self._active = local()

    def key(self, session_id, user_id):
        identity = json.dumps([str(user_id), str(session_id)], separators=(",", ":"))
        return self.prefix + hashlib.sha256(identity.encode()).hexdigest()

    @contextmanager
    def guard(self, session_id, user_id):
        from app.services.agent_harness import bounded_timeout
        lock = self.client.lock(self.key(session_id, user_id) + ":lock",
            timeout=120, blocking_timeout=bounded_timeout(2), thread_local=False)
        try:
            if not lock.acquire():
                raise SkinSessionUnavailable("skin session busy")
        except Exception:
            raise SkinSessionUnavailable("skin session unavailable") from None
        self._active.lock = lock
        try:
            yield
        finally:
            self._active.lock = None
            try:
                lock.release()
            except Exception:
                # Persistence has already checked ownership. A lost lock is not
                # permission to rerun an already committed database operation.
                pass

    def get(self, session_id, user_id):
        try:
            raw = self.client.get(self.key(session_id, user_id))
            if raw is None:
                return None
            if len(raw) > 512 * 1024:
                raise ValueError("oversized session")
            data = json.loads(raw)
            if data.get("user_id") != user_id or not isinstance(data.get("state"), dict) or not isinstance(data.get("last_response"), dict):
                raise ValueError("invalid session")
            return SessionEntry(**data)
        except Exception:
            raise SkinSessionUnavailable("skin session unavailable") from None

    def put(self, session_id, user_id, state, last_response):
        def encode(value):
            if isinstance(value, (date, datetime)):
                return value.isoformat()
            raise TypeError("non JSON draft value")
        try:
            entry = SessionEntry(user_id, state, last_response, time())
            raw = json.dumps(asdict(entry), ensure_ascii=False, allow_nan=False, default=encode)
            if len(raw.encode()) > 512 * 1024:
                raise ValueError("oversized session")
            lock = getattr(self._active, "lock", None)
            if lock is not None and not lock.owned():
                raise ValueError("session lease expired")
            self.client.set(self.key(session_id, user_id), raw, ex=self.ttl_seconds)
        except Exception:
            raise SkinSessionUnavailable("skin session could not be saved") from None

    def delete(self, session_id, user_id):
        try:
            self.client.delete(self.key(session_id, user_id))
        except Exception:
            raise SkinSessionUnavailable("skin session could not be cleared") from None


@lru_cache(maxsize=4)
def _runtime(url, ttl):
    if not url:
        return SkinSessionStore(ttl)
    from redis import Redis
    return RedisSkinSessionStore(Redis.from_url(url, socket_timeout=2,
        socket_connect_timeout=2, decode_responses=True), ttl)


def runtime_session_store(ttl_seconds=3600):
    return _runtime(os.getenv("REDIS_URL", "").strip(), ttl_seconds)
