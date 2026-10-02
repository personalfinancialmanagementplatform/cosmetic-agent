import pytest

from app.services.knowledge_explorer_service import KnowledgeExplorerService


class FakeRepository:
    def search(self, query, *, limit=12):
        return [{"id": "n1", "type": "Ingredient", "name": query, "description": "", "properties": {}}]

    def neighborhood(self, node_id, *, limit=18):
        if node_id == "missing":
            return None
        return {
            "center": {
                "id": node_id,
                "type": "Ingredient",
                "name": "維他命C",
                "description": "抗氧化成分",
                "properties": {"name_zh": "維他命C"},
            },
            "nodes": [
                {"id": node_id, "type": "Ingredient", "name": "維他命C", "description": "抗氧化成分", "properties": {}},
                {"id": "c1", "type": "SkinConcern", "name": "暗沉", "description": "", "properties": {}},
            ],
            "edges": [
                {
                    "id": "e1",
                    "source": node_id,
                    "target": "c1",
                    "relation": "SUITABLE_FOR_CONCERN",
                    "relation_label": "照護關聯",
                    "evidence_status": "needs-review",
                    "properties": {},
                }
            ],
        }


class FakeSeedRepository:
    def status(self):
        return {"ok": True}

    def search(self, query, *, limit=12):
        return []

    def neighborhood(self, node_id, *, depth=2, limit=60):
        return None

    def explore(self, query, *, depth=2, limit=60):
        return None


class FakeTerraClient:
    calls = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return "維他命C是常見的抗氧化成分，圖譜顯示它與暗沉照護有關。"


class FailingTerraClient:
    def complete(self, **kwargs):
        raise RuntimeError("provider unavailable")


class FakeResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"choices": [{"message": {"content": "維他命C與暗沉照護有關。"}}]}


class FakeTaideClient:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def post(self, url, **kwargs):
        assert url == "http://127.0.0.1:8200/v1/chat/completions"
        assert kwargs["json"]["model"] == "taide-12b"
        return FakeResponse()


def build_service(**kwargs):
    return KnowledgeExplorerService(
        repository=FakeRepository(),
        seed_repository=FakeSeedRepository(),
        **kwargs,
    )


@pytest.mark.asyncio
async def test_explain_uses_terra_by_default(monkeypatch):
    monkeypatch.delenv("KNOWLEDGE_EXPLAINER_PROVIDER", raising=False)
    FakeTerraClient.calls.clear()
    service = build_service(terra_client_factory=FakeTerraClient)
    result = await service.explain("n1")
    assert result["fallback"] is False
    assert result["provider"] == "terra"
    assert result["model"] == "gpt-5.6-terra"
    assert result["citations"]["node_ids"] == ["c1", "n1"]
    assert result["citations"]["edge_ids"] == ["e1"]
    assert "尚待人工複核" in result["explanation"]
    assert FakeTerraClient.calls[0]["temperature"] == 0


@pytest.mark.asyncio
async def test_explain_can_use_explicit_experimental_taide(monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_EXPLAINER_PROVIDER", "taide")
    monkeypatch.setenv("KNOWLEDGE_TAIDE_ENABLED", "1")
    service = build_service(client_factory=FakeTaideClient)
    result = await service.explain("n1")
    assert result["fallback"] is False
    assert result["provider"] == "taide-vllm"
    assert result["model"] == "taide-12b"


@pytest.mark.asyncio
async def test_taide_requires_both_provider_and_experimental_flag(monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_EXPLAINER_PROVIDER", "taide")
    monkeypatch.delenv("KNOWLEDGE_TAIDE_ENABLED", raising=False)
    service = build_service(client_factory=FakeTaideClient)
    result = await service.explain("n1")
    assert result["fallback"] is True
    assert result["provider"] == "graph-fallback"
    assert result["reason"] == "taide_disabled"


@pytest.mark.asyncio
async def test_explainer_off_uses_deterministic_fallback(monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_EXPLAINER_PROVIDER", "off")
    service = build_service(terra_client_factory=FakeTerraClient)
    result = await service.explain("n1")
    assert result["fallback"] is True
    assert result["provider"] == "graph-fallback"
    assert result["reason"] == "explainer_off"
    assert "抗氧化" in result["explanation"]


@pytest.mark.asyncio
async def test_terra_failure_falls_back_without_calling_taide(monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_EXPLAINER_PROVIDER", "terra")
    monkeypatch.setenv("KNOWLEDGE_TAIDE_ENABLED", "1")
    service = build_service(terra_client_factory=FailingTerraClient)
    result = await service.explain("n1")
    assert result["fallback"] is True
    assert result["reason"] == "terra_unavailable"
    assert result["provider"] == "graph-fallback"


@pytest.mark.asyncio
async def test_missing_node_returns_none(monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_EXPLAINER_PROVIDER", "terra")
    service = build_service(terra_client_factory=FakeTerraClient)
    assert await service.explain("missing") is None


def test_status_reports_terra_default(monkeypatch):
    monkeypatch.delenv("KNOWLEDGE_EXPLAINER_PROVIDER", raising=False)
    service = build_service(terra_client_factory=FakeTerraClient)
    status = service.status()
    assert status["provider"] == "terra"
    assert status["model"] == "gpt-5.6-terra"
    assert status["taide_experimental"] is True
