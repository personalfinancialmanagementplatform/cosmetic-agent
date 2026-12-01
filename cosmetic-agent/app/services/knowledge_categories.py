"""Deterministic search categories constrain only the graph centre, not care advice."""
from __future__ import annotations
from typing import Any
from app.repositories.reviewed_cloud_repository import reviewed_graph

CATEGORY_TYPES = {
    "ingredient": frozenset({"Ingredient", "IngredientCategory"}),
    "concern": frozenset({"SkinConcern", "Concern", "Symptom", "ConcernCategory"}),
    "care": frozenset({"CareNeed", "Care", "Function"}),
    "drug": frozenset({"Drug", "Medication", "DrugActiveIngredient", "DrugProduct", "DrugClass", "ApprovedIndication"}),
}


class KnowledgeCategoryMismatch(ValueError):
    def __init__(self, category: str, query: str, candidates: list[dict[str, Any]]):
        super().__init__("knowledge_category_mismatch")
        self.category = category
        self.query = query
        self.candidate_entities = [
            {"id": str(node.get("id") or ""), "name": str(node.get("name") or ""), "type": str(node.get("type") or "")}
            for node in candidates[:4]
        ]


def select_category_candidates(
    candidates: list[dict[str, Any]], category: str, query: str,
    *, alias_graphs: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if category == "all":
        return candidates
    if category not in CATEGORY_TYPES:
        raise ValueError("unsupported knowledge category")
    def matches(node: dict[str, Any]) -> bool:
        if node.get("type") in CATEGORY_TYPES[category]:
            return True
        if node.get("type") != "AliasTerm":
            return False
        node_id = str(node.get("id") or "")
        raw_graph = (alias_graphs or {}).get(node_id)
        if raw_graph is None:
            return False
        graph = reviewed_graph(raw_graph)
        if not graph or str(graph["center"].get("id")) != node_id:
            return False
        targets = {str(edge["target"]) for edge in graph.get("edges", [])
                   if edge.get("relation") == "MAY_REFER_TO" and str(edge.get("source")) == node_id}
        return any(str(target.get("id")) in targets and target.get("type") in CATEGORY_TYPES[category]
                   for target in graph.get("nodes", []))

    # Keep the alias as centre: e.g. A 酸 can mean two different drugs. Never
    # silently pick one drug or relabel the alias to fit the selected category.
    selected = [node for node in candidates if matches(node)]
    if not selected:
        raise KnowledgeCategoryMismatch(category, query, candidates)
    return selected
