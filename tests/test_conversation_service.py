from types import SimpleNamespace

from app.services.conversation_service import ConversationService


class FakeMemory:
    def __init__(self) -> None:
        self.deleted = None

    def list_conversations(self):
        return [{"conversation_id": "c1"}]

    def rename_conversation(self, conversation_id, title):
        return {"conversation_id": conversation_id, "title": title}

    def delete_conversation(self, conversation_id):
        self.deleted = conversation_id
        return True

    def get_history(self, *, lastn):
        return [{"role": "user", "content": str(lastn)}]


def build_service(monkeypatch):
    monkeypatch.setenv("AUTH_STORAGE_BACKEND", "neo4j")
    memory = FakeMemory()
    sessions = {("u1", "normalized-c1"): object()}
    service = ConversationService(
        agent_provider=lambda **kwargs: SimpleNamespace(memory=memory),
        normalize_conversation_id=lambda value: f"normalized-{value}",
        sessions=sessions,
        conversation_limit_status=lambda messages, policy: {"count": len(messages), "policy": policy},
        conversation_limit_policy="limit-policy",
    )
    return service, memory, sessions


def test_conversation_service_preserves_lifecycle(monkeypatch):
    service, memory, sessions = build_service(monkeypatch)
    assert service.list(user_id="u1") == [{"conversation_id": "c1"}]
    draft = service.create_draft()
    assert len(draft["conversation_id"]) == 32
    assert draft["title"] == "新對話"
    assert service.rename(user_id="u1", conversation_id="c1", title="新標題") == {
        "conversation_id": "c1",
        "title": "新標題",
    }
    assert service.delete(user_id="u1", conversation_id="c1") == "normalized-c1"
    assert memory.deleted == "normalized-c1"
    assert sessions == {}


def test_conversation_service_history_includes_limit(monkeypatch):
    service, _, _ = build_service(monkeypatch)
    messages, limit = service.history(user_id="u1", conversation_id="c1", lastn=25)
    assert messages == [{"role": "user", "content": "25"}]
    assert limit == {"count": 1, "policy": "limit-policy"}
