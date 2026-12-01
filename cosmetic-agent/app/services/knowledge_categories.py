"""Deterministic search categories constrain only the graph centre, not care advice."""
from __future__ import annotations
from typing import Any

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
) -> list[dict[str, Any]]:
    if category == "all":
        return candidates
    if category not in CATEGORY_TYPES:
        raise ValueError("unsupported knowledge category")
    selected = [node for node in candidates if node.get("type") in CATEGORY_TYPES[category]]
    if not selected:
        raise KnowledgeCategoryMismatch(category, query, candidates)
    return selected
