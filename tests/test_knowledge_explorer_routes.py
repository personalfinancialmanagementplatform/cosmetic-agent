from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.knowledge_explorer import create_knowledge_explorer_router


class FakeService:
    def status(self):
        return {"ok": True, "feature_enabled": True, "taide_enabled": False}

    def search(self, query, *, limit=12):
        return [{"id": "n1", "name": query, "type": "Ingredient", "description": "", "properties": {}}]

    def neighborhood(self, node_id, *, limit=18):
        return {"center": {"id": node_id}, "nodes": [], "edges": []}

    def explore(self, query, *, depth=2, limit=60):
        return {
            "center": {"id": "concern_rosacea", "name": "酒糟性皮膚炎"},
            "nodes": [],
            "edges": [],
            "groups": [],
            "resolution": {"query": query, "strategy": "normalized-alias"},
        }

    async def explain(self, node_id):
        return {"ok": True, "node_id": node_id, "fallback": True, "explanation": "圖譜說明"}


def build_client():
    app = FastAPI()
    service = FakeService()
    app.include_router(create_knowledge_explorer_router(lambda: service))
    return TestClient(app)


def test_feature_flag_hides_routes_by_default(monkeypatch):
    monkeypatch.delenv("KNOWLEDGE_GRAPH_ENABLED", raising=False)
    response = build_client().get("/api/knowledge/status")
    assert response.status_code == 404


def test_enabled_routes_return_injected_service_data(monkeypatch):
    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "1")
    client = build_client()
    assert client.get("/api/knowledge/status").status_code == 200
    search = client.get("/api/knowledge/search", params={"q": "維他命C"})
    assert search.status_code == 200
    assert search.json()["nodes"][0]["name"] == "維他命C"
    explore = client.get("/api/knowledge/explore", params={"q": "酒糟肌"})
    assert explore.status_code == 200
    assert explore.json()["center"]["id"] == "concern_rosacea"
    explain = client.post("/api/knowledge/explain", json={"node_id": "n1"})
    assert explain.status_code == 200
    assert explain.json()["fallback"] is True
