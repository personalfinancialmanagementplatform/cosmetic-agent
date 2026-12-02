from copy import deepcopy

import pytest

from app.services.knowledge_categories import KnowledgeCategoryMismatch, select_category_candidates


def fixture():
    alias = {"id": "alias", "name": "A 酸", "type": "AliasTerm"}
    nodes = [alias, {"id": "topical", "type": "DrugActiveIngredient"},
             {"id": "oral", "type": "DrugActiveIngredient"}]
    edges = [{"id": target, "source": "alias", "target": target, "relation": "MAY_REFER_TO",
              "evidence_status": "official-regulatory", "source_ids": ["source"],
              "source_locator": "section", "evidence_reference": "section", "reviewed_at": "2026-12-01"}
             for target in ("topical", "oral")]
    return alias, {"center": alias, "nodes": nodes, "edges": edges}


def test_reviewed_drug_alias_keeps_both_meanings_without_relabeling():
    alias, graph = fixture()
    original = deepcopy(graph)
    assert select_category_candidates([alias], "drug", "A酸", alias_graphs={"alias": graph}) == [alias]
    assert graph == original
    assert alias["type"] == "AliasTerm"
    with pytest.raises(KnowledgeCategoryMismatch):
        select_category_candidates([alias], "ingredient", "A酸", alias_graphs={"alias": graph})


@pytest.mark.parametrize("change", ["unreviewed", "reverse", "unrelated", "missing-source"])
def test_alias_category_requires_reviewed_outgoing_alias_evidence(change):
    alias, graph = fixture()
    for edge in graph["edges"]:
        if change == "unreviewed": edge["evidence_status"] = "needs-review"
        if change == "reverse": edge["source"], edge["target"] = edge["target"], edge["source"]
        if change == "unrelated": edge["relation"] = "REQUIRES_CAUTION"
        if change == "missing-source": edge["source_ids"] = []
    with pytest.raises(KnowledgeCategoryMismatch):
        select_category_candidates([alias], "drug", "A酸", alias_graphs={"alias": graph})
