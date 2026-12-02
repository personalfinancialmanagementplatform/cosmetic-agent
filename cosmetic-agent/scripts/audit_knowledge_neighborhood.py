"""Offline neighborhood contract audit; never imports application clients.

This measures the checked-in snapshot against the actual pure projection
functions. It neither reads the cloud nor certifies clinical claims. Run only
after related changes: python scripts/audit_knowledge_neighborhood.py.
"""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data/knowledge_graph/v1/knowledge_map.json"
OUTPUT = ROOT / "data/knowledge_audits/knowledge_neighborhood.json"


def pure_module(relative: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seed = pure_module("app/repositories/knowledge_seed_repository.py", "neighborhood_seed")
view = pure_module("app/services/knowledge_graph_view.py", "neighborhood_view")


def extracted_contracts():
    """Compile only named pure AST definitions, excluding all app imports."""
    namespace = {"Any": Any, "deepcopy": deepcopy, "date": date,
                 "apply_graph_view": view.apply_graph_view}
    selected = []
    for relative, names in (
        ("app/repositories/reviewed_cloud_repository.py",
         {"APPROVED_STATUSES", "PUBLIC_RELATIONS", "reviewed_graph"}),
        ("app/services/knowledge_query_pipeline.py", {"ALLOWED_KNOWLEDGE_RELATIONS"}),
    ):
        tree = ast.parse((ROOT / relative).read_text())
        for item in tree.body:
            if isinstance(item, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id in names for target in item.targets
            ):
                selected.append(item)
            elif isinstance(item, ast.FunctionDef) and item.name in names:
                selected.append(item)
            elif isinstance(item, ast.ClassDef) and item.name == "KnowledgeQueryPipeline":
                method = next(child for child in item.body
                              if isinstance(child, ast.FunctionDef) and child.name == "_filter_graph")
                method.decorator_list = []
                selected.append(method)
    exec(compile(ast.Module(body=selected, type_ignores=[]), "pure_neighborhood_contracts", "exec"), namespace)
    return namespace


CONTRACTS = extracted_contracts()
reviewed_graph = CONTRACTS["reviewed_graph"]
filter_graph = CONTRACTS["_filter_graph"]


def edge_ids(graph):
    return [edge["id"] for edge in graph["edges"]]


def cloud_rejection_reasons(edge, nodes, center_id):
    reasons = []
    if edge.get("relation") not in CONTRACTS["PUBLIC_RELATIONS"]:
        reasons.append("cloud_relation_policy")
    if edge.get("evidence_status") not in CONTRACTS["APPROVED_STATUSES"]:
        reasons.append("evidence_status")
    sources = edge.get("source_ids")
    if not isinstance(sources, list) or not sources or not all(
        isinstance(value, str) and value.strip() for value in sources
    ):
        reasons.append("source_ids")
    for field in ("id", "source_locator", "evidence_reference"):
        if not str(edge.get(field) or "").strip():
            reasons.append(field)
    try:
        date.fromisoformat(str(edge.get("reviewed_at") or ""))
    except ValueError:
        reasons.append("reviewed_at")
    if edge.get("source") not in nodes or edge.get("target") not in nodes:
        reasons.append("missing_endpoint")
    if center_id not in (edge.get("source"), edge.get("target")):
        reasons.append("not_center_incident")
    if not reasons:
        single = {"center": nodes[center_id],
                  "nodes": [nodes[edge["source"]], nodes[edge["target"]]], "edges": [edge]}
        if not reviewed_graph(single)["edges"]:
            reasons.append("source_evidence_hold")
    return reasons


def slim_graph(graph):
    node_keys = ("id", "name", "type", "entity_category", "type_label_zh")
    edge_keys = ("id", "source", "target", "relation", "relation_label",
                 "direction_from_center", "display_label_zh", "display_group",
                 "evidence_status", "source_ids", "source_locator", "reviewed_at",
                 "evidence_reference")
    return {"center": {key: graph["center"][key] for key in node_keys if key in graph["center"]},
            "nodes": [{key: node[key] for key in node_keys if key in node} for node in graph["nodes"]],
            "edges": [{key: edge[key] for key in edge_keys if key in edge} for edge in graph["edges"]]}


def build_report():
    repository = seed.KnowledgeSeedRepository(SNAPSHOT)
    nodes = repository.nodes
    edges = repository.edges
    types = Counter(node["type"] for node in nodes.values())
    matrix = Counter((nodes[e["source"]]["type"], e["relation"], nodes[e["target"]]["type"])
                     for e in edges if e["source"] in nodes and e["target"] in nodes)
    centers = []
    graphs = {}
    for node_id, node in sorted(nodes.items()):
        raw = repository.neighborhood(node_id, depth=1, limit=120)
        local = filter_graph(raw)
        cloud = filter_graph(reviewed_graph(raw))
        local_ids, cloud_ids = set(edge_ids(local)), set(edge_ids(cloud))
        rejections = []
        for edge in raw["edges"]:
            reasons = cloud_rejection_reasons(edge, nodes, node_id)
            if edge["relation"] not in CONTRACTS["ALLOWED_KNOWLEDGE_RELATIONS"]:
                reasons.append("pipeline_relation_policy")
            if edge["relation"] not in view.VIEW_PROFILES.get(node["type"], ()):
                reasons.append("center_type_profile")
            if reasons:
                rejections.append({"edge_id": edge["id"], "relation": edge["relation"], "reasons": reasons})
        neighbors = defaultdict(set)
        for edge in raw["edges"]:
            direction = "outgoing" if edge["source"] == node_id else "incoming"
            other = edge["target"] if direction == "outgoing" else edge["source"]
            neighbors[(direction, edge["relation"], nodes[other]["type"])].add(other)
        centers.append({
            "id": node_id, "name": node["name"], "type": node["type"],
            "raw_degree": len(raw["edges"]), "raw_edge_ids": edge_ids(raw),
            "snapshot_pipeline_edge_ids": edge_ids(local),
            "snapshot_through_cloud_policy_edge_ids": edge_ids(cloud),
            "cloud_only_dropped_edge_ids": sorted(local_ids - cloud_ids),
            "policy_rejections": rejections,
            "observed_neighbors": [{"direction": direction, "relation": relation,
                                    "neighbor_type": neighbor_type, "node_ids": sorted(ids)}
                                   for (direction, relation, neighbor_type), ids in sorted(neighbors.items())],
        })
        graphs[node_id] = local
    representative_centers = {}
    for node_type in sorted(types):
        candidates = [row for row in centers if row["type"] == node_type]
        best = min(candidates, key=lambda row: (-len(row["snapshot_pipeline_edge_ids"]), -row["raw_degree"], row["id"]))
        representative_centers[node_type] = slim_graph(graphs[best["id"]])
    alias_terms = []
    for node in nodes.values():
        if node["type"] != "AliasTerm":
            continue
        hits = repository.search(node["name"], limit=30)
        related = [edge for edge in edges if node["id"] in (edge["source"], edge["target"])]
        alias_terms.append({"id": node["id"], "name": node["name"],
                            "search_result_ids": [hit["id"] for hit in hits],
                            "relations": [{"id": e["id"], "relation": e["relation"],
                                           "source": e["source"], "target": e["target"]} for e in related],
                            "ambiguous": len([e for e in related if e["relation"] == "MAY_REFER_TO"]) > 1})
    profiles = []
    for node_type, profile in view.VIEW_PROFILES.items():
        observed = sorted({e["relation"] for e in edges
                           if nodes[e["source"]]["type"] == node_type or nodes[e["target"]]["type"] == node_type})
        profiles.append({"center_type": node_type, "label_zh": view.ENTITY_CATEGORIES[node_type][1],
                         "snapshot_node_count": types[node_type], "allowed_relations": list(profile),
                         "observed_relations": observed,
                         "observed_but_profile_hidden": sorted(set(observed) - set(profile)),
                         "profile_relations_not_observed": sorted(set(profile) - set(observed))})
    unique_pairs = defaultdict(list)
    for edge in edges:
        unique_pairs[tuple(sorted((edge["source"], edge["target"])))].append(edge["id"])
    source_paths = [SNAPSHOT, ROOT / "app/repositories/knowledge_seed_repository.py",
                    ROOT / "app/repositories/reviewed_cloud_repository.py",
                    ROOT / "app/services/knowledge_query_pipeline.py",
                    ROOT / "app/services/knowledge_graph_view.py",
                    ROOT / "app/services/knowledge_categories.py",
                    ROOT / "app/api/routes/knowledge_explorer.py",
                    ROOT.parent / "frontend/app/knowledge-map/page.tsx",
                    ROOT.parent / "frontend/lib/knowledge-model-gate.ts",
                    ROOT.parent / "frontend/lib/knowledge-demo.ts",
                    ROOT.parent / "frontend/components/AppShell.tsx"]
    return {
        "schema_version": 1,
        "scope": "checked-in snapshot through actual pure repository/view filters; NOT a live-cloud audit",
        "clinical_review": "Not performed. Absent relations are coverage/policy observations, not missing medical facts.",
        "source_files": [{"path": str(path.relative_to(ROOT.parent)),
                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in source_paths],
        "snapshot": {"metadata": repository.data.get("metadata"), "actual_nodes": len(nodes),
                     "actual_edges": len(edges), "node_types": dict(sorted(types.items())),
                     "relation_counts": dict(sorted(Counter(e["relation"] for e in edges).items()))},
        "policies": {"cloud_public_relations": sorted(CONTRACTS["PUBLIC_RELATIONS"]),
                     "pipeline_public_relations": sorted(CONTRACTS["ALLOWED_KNOWLEDGE_RELATIONS"]),
                     "pipeline_not_cloud_relations": sorted(CONTRACTS["ALLOWED_KNOWLEDGE_RELATIONS"] - CONTRACTS["PUBLIC_RELATIONS"]),
                     "snapshot_relations_outside_pipeline": sorted({e["relation"] for e in edges} - CONTRACTS["ALLOWED_KNOWLEDGE_RELATIONS"]),
                     "public_evidence_statuses": sorted(CONTRACTS["APPROVED_STATUSES"]),
                     "cloud_required_evidence_fields": ["id", "source_ids", "source_locator", "evidence_reference", "reviewed_at"],
                     "graph_view_max_edges": 24,
                     "missing_snapshot_types": sorted(set(view.VIEW_PROFILES) - set(types))},
        "relation_matrix": [{"source_type": source, "relation": relation, "target_type": target, "count": count}
                            for (source, relation, target), count in sorted(matrix.items())],
        "center_profiles": profiles,
        "centers": centers,
        "alias_terms": alias_terms,
        "representative_graphs": representative_centers,
        "findings": {
            "metadata_count_mismatch": {"nodes": repository.data.get("metadata", {}).get("node_count") != len(nodes),
                                        "edges": repository.data.get("metadata", {}).get("edge_count") != len(edges)},
            "snapshot_zero_raw_degree": [r["id"] for r in centers if r["raw_degree"] == 0],
            "nonempty_raw_but_empty_pipeline": [r["id"] for r in centers if r["raw_degree"] and not r["snapshot_pipeline_edge_ids"]],
            "nonempty_pipeline_but_empty_cloud_projection": [r["id"] for r in centers if r["snapshot_pipeline_edge_ids"] and not r["snapshot_through_cloud_policy_edge_ids"]],
            "multiple_edges_per_unordered_pair": [{"endpoints": list(pair), "edge_ids": ids}
                                                   for pair, ids in sorted(unique_pairs.items()) if len(ids) > 1],
        },
        "frontend_contract": {
            "category_tabs": "Queries send category; backend constrains center type while keeping cross-category neighbors.",
            "initial_visible_nodes_including_center": {"desktop": 8, "mobile": 5},
            "node_selection": "Shows existing data first; separate explicit buttons request explanation or node-ID expansion.",
            "node_expansion": "Bounded node-ID repository read (max 30), no model/embedding/reranker; loaded relations paginate 6 per page.",
            "model_admission": "Query/explanation share one per-page gate; uncertain timeout/cancellation requires explicit confirmation, no retry.",
            "demo": "Explicit demo=1 uses bundled aliases, graphs and summaries; not a live model evaluation.",
            "edge_rendering": "Only visible endpoints; deduplicates by unordered endpoint pair (not relation).",
            "direction": "Canonical source-to-target is retained; canvas uses forward relation_label rather than inverse display_label_zh.",
            "evidence": "validateGraph accepts verified/official-regulatory; cloud adapter also requires source locator/reference/date.",
        },
    }


def write_report(report):
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    result = build_report()
    write_report(result)
    print(json.dumps({"report": str(OUTPUT), "nodes": result["snapshot"]["actual_nodes"],
                      "edges": result["snapshot"]["actual_edges"], "center_types": len(result["center_profiles"])}))
