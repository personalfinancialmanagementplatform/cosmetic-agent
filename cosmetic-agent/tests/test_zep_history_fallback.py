from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from database.postgres.repositories import conversation_message
from tools.getzep.zep_memory_adapter import ZepMemoryAdapter


class _UnauthorizedZep(Exception):
    status_code = 401


class _UnavailableThread:
    def get(self, **_kwargs):
        raise _UnauthorizedZep()


def _adapter(user_id: str) -> ZepMemoryAdapter:
    adapter = object.__new__(ZepMemoryAdapter)
    adapter.user_id = user_id
    adapter.conversation_id = "fallback-test"
    adapter.thread_id = "fallback-test"
    adapter.client = SimpleNamespace(thread=_UnavailableThread())
    return adapter


def test_get_history_uses_postgres_when_zep_is_unauthorized(monkeypatch):
    user_id = str(uuid4())
    created_at = datetime.now(timezone.utc)

    def history(**kwargs):
        assert kwargs == {
            "user_id": user_id,
            "conversation_id": "fallback-test",
            "lastn": 20,
        }
        return [
            {
                "id": 9,
                "role": "assistant",
                "content": "fallback reply",
                "metadata": {"quick_replies": ["next"]},
                "created_at": created_at,
            }
        ]

    monkeypatch.setattr(
        conversation_message.postgres_conversation_message_repository,
        "history",
        history,
    )

    assert _adapter(user_id).get_history(lastn=20) == [
        {
            "id": "9",
            "role": "assistant",
            "content": "fallback reply",
            "metadata": {"quick_replies": ["next"]},
            "created_at": created_at.isoformat(),
            "quick_replies": ["next"],
            "cards": [],
        }
    ]


def test_guest_history_fails_open_without_postgres_uuid(monkeypatch):
    def history(**_kwargs):
        raise ValueError("guest ids are not PostgreSQL UUIDs")

    monkeypatch.setattr(
        conversation_message.postgres_conversation_message_repository,
        "history",
        history,
    )

    assert _adapter("guest-smoke").get_history(lastn=20) == []
