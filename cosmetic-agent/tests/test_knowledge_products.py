from contextlib import nullcontext

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.knowledge_explorer import create_knowledge_explorer_router
from app.repositories.knowledge_product_repository import (
    KnowledgeProductRepository, KnowledgeProductNotFound, INGREDIENTS, serialize_product,
)


class Result:
    def __init__(self, rows): self.rows = rows
    def data(self): return self.rows


class Graph:
    def __init__(self, *results): self.results = list(results); self.calls = []
    def session(self, **kwargs):
        assert kwargs == {"default_access_mode": "READ"}
        return nullcontext(self)
    def begin_transaction(self, **kwargs):
        assert kwargs == {"timeout": 8}
        return nullcontext(self)
    def run(self, query, **params):
        self.calls.append((query, params))
        return Result(self.results.pop(0))


def product(sku):
    return {"sku": sku, "name": "測試保養品", "source_url": "https://shop.example/item/" + sku,
            "ingredient_source_url": "https://shop.example/inci", "matched_ingredient": "Glycerin",
            "inci_match": True, "brand": "品牌", "category": "乳液"}


def test_product_bridge_uses_exact_identity_and_requires_catalog_evidence():
    graph = Graph([{"name": "甘油", "type": "Ingredient"}], [product("1"), product("2"), product("3")])
    out = KnowledgeProductRepository(graph).products("ingredient_glycerin", limit=2)
    assert [p["id"] for p in out["products"]] == ["1", "2"]
    assert out["has_more"] is True
    query, params = graph.calls[1]
    assert params["terms"] == ["glycerin", "甘油"]
    assert "ethylhexylglycerin" not in params["terms"]
    assert "[:CONTAINS]" in query and "p.ingredients_inci" in query and "p.ingredients_list" in query
    assert "p.product_type IN $types" in query
    assert "supplement" not in params["types"]
    assert params["limit"] == 3 and params["offset"] == 0
    assert out["products"][0]["evidence_kind"] == "ingredient_list"


def test_similar_chemicals_are_not_silently_merged():
    assert "sodium hyaluronate" not in INGREDIENTS["ingredient_hyaluronic_acid"][1]
    assert "ceramide np" not in INGREDIENTS["ingredient_ceramide"][1]


def test_care_entry_only_uses_reviewed_live_relationships():
    graph = Graph([{"name": "乾燥脫皮", "type": "SkinConcern"}], [{"id": "ingredient_glycerin"}])
    out = KnowledgeProductRepository(graph).products("concern_dry_flaky_skin")
    assert out["ingredients"] == [{"id": "ingredient_glycerin", "name": "甘油"}]
    assert not out["products"]
    assert "SUPPORTS_NEED" in graph.calls[1][0] and "RELEVANT_TO_CARE" in graph.calls[1][0]
    assert "d.evidence_status = 'verified'" in graph.calls[1][0]


def test_unknown_node_does_not_query_database():
    graph = Graph()
    with pytest.raises(KnowledgeProductNotFound):
        KnowledgeProductRepository(graph).products("ingredient_retinol")
    assert graph.calls == []


@pytest.mark.parametrize("rows", [[], [{"name": "wrong", "type": "SkinConcern"}],
    [{"name": "duplicate", "type": "Ingredient"}] * 2])
def test_unpublished_missing_or_ambiguous_node_is_not_exposed(rows):
    graph = Graph(rows)
    with pytest.raises(KnowledgeProductNotFound):
        KnowledgeProductRepository(graph).products("ingredient_glycerin")
    assert len(graph.calls) == 1
    assert "n.publication_status = 'published'" in graph.calls[0][0]


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,bad", "https://user:secret@example.com/x", ""])
def test_product_requires_safe_source_link(url):
    assert serialize_product({**product("a"), "source_url": url}) is None


def test_empty_results_are_success_not_infrastructure_error():
    out = KnowledgeProductRepository(Graph([{"name": "甘油", "type": "Ingredient"}], [])).products("ingredient_glycerin")
    assert out["ok"] and out["products"] == [] and not out["has_more"]


def client(repository):
    app = FastAPI()
    app.include_router(create_knowledge_explorer_router(product_repository_provider=lambda: repository))
    return TestClient(app)


def test_route_pagination_and_feature_gate(monkeypatch):
    repo = KnowledgeProductRepository(Graph([{"name": "甘油", "type": "Ingredient"}], [product("a")]))
    c = client(repo)
    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "0")
    assert c.get("/api/knowledge/products/ingredient_glycerin").status_code == 404
    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "1")
    assert c.get("/api/knowledge/products/ingredient_glycerin?limit=100").status_code == 422
    assert c.get("/api/knowledge/products/ingredient_glycerin?offset=-1").status_code == 422
    assert c.get("/api/knowledge/products/ingredient_glycerin").json()["products"][0]["id"] == "a"


def test_route_database_failure_is_503_with_no_internal_details(monkeypatch):
    class Broken:
        def products(self, *args, **kwargs): raise RuntimeError("private database detail")
    monkeypatch.setenv("KNOWLEDGE_GRAPH_ENABLED", "1")
    response = client(Broken()).get("/api/knowledge/products/ingredient_glycerin")
    assert response.status_code == 503
    assert "private" not in response.text
    assert response.json()["detail"]["code"] == "knowledge_products_unavailable"
