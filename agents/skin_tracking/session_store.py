from __future__ import annotations

from dataclasses import dataclass
from threading import RLock
from time import time


@dataclass
class SessionEntry:
    user_id: str
    state: dict
    last_response: dict
    updated_at: float


class SkinSessionStore:
    """Skin Tracking 專用的開發期 session store；publish 時可換成 Redis adapter。"""

    def __init__(self, ttl_seconds: int = 3600):
        self.ttl_seconds = ttl_seconds
        self._items: dict[str, SessionEntry] = {}
        self._lock = RLock()

    def get(self, session_id: str, user_id: str) -> SessionEntry | None:
        with self._lock:
            entry = self._items.get(session_id)
            if not entry or entry.user_id != user_id:
                return None
            if time() - entry.updated_at > self.ttl_seconds:
                self._items.pop(session_id, None)
                return None
            return entry

    def put(self, session_id: str, user_id: str, state: dict, last_response: dict) -> None:
        with self._lock:
            self._items[session_id] = SessionEntry(user_id, state, last_response, time())

    def delete(self, session_id: str, user_id: str) -> None:
        with self._lock:
            entry = self._items.get(session_id)
            if entry and entry.user_id == user_id:
                self._items.pop(session_id, None)
