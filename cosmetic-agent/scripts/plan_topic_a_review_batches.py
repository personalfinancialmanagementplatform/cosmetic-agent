#!/usr/bin/env python3
"""Plan A-topic review batches offline; never approve, publish, or write a DB."""
from __future__ import annotations

import argparse
import hashlib
import json
import signal

import build_topic_a_candidate as builder

PACKAGES = ("A1", "A2", "A3", "A4", "A5")
LIMITS = {"sources": 20, "new_nodes": 50, "edges": 100}
HOLDS = builder.AUDITS / "demo_evidence_holds_2026-12-01.json"
OUTPUT = builder.AUDITS / "topic_a_review_plan_2026-12-01.json"


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    return hashlib.sha256(raw.encode()).hexdigest()


def indexed(records, kind):
    result = {record["id"]: record for record in records}
    if len(result) != len(records):
        raise ValueError(f"duplicate {kind} identity")
    return result


def make_plan(candidate, baseline, ownership, holds, *, baseline_sha256,
              holds_sha256, ownership_sha256):
    """Return an audit-only plan with first-use node creation and exact references."""
    if (candidate.get("review_status") != "needs-review"
            or candidate.get("reviewer") is not None
            or candidate.get("clinical_approval", False)):
        raise ValueError("planner accepts pending candidates only, not publication approval")
    if any(record.get("baseline_sha256") != baseline_sha256
           for record in (candidate, ownership, holds)):
        raise ValueError("candidate, ownership, and holds must bind to the same baseline")
    base_nodes = indexed(baseline["nodes"], "baseline node")
    new_nodes = indexed(candidate["proposed_nodes"], "candidate node")
    base_edges = indexed(baseline["edges"], "baseline edge")
    new_edges = indexed(candidate["proposed_edges"], "candidate edge")
    sources = indexed(candidate["sources"], "candidate source")
    if set(base_nodes) & set(new_nodes) or set(base_edges) & set(new_edges):
        raise ValueError("candidate must contain new identities only")
    if any(node.get("owner") != "A" for node in new_nodes.values()):
        raise ValueError("candidate nodes must be owned by A")
    if any(edge.get("work_package") not in PACKAGES
           or edge.get("evidence_status") != "needs-review"
           for edge in new_edges.values()):
        raise ValueError("candidate edges require an A work package and pending review")

    held = {item["edge_id"] for item in holds["withheld_edges"]}
    if (not held <= set(base_edges)
            or any(not item.get("reason_zh", "").strip() for item in holds["withheld_edges"])):
        raise ValueError("evidence hold must identify a baseline edge and reason")
    description_holds = set(holds.get("withheld_node_descriptions", []))
    if not description_holds <= set(base_nodes):
        raise ValueError("description hold must identify a baseline node")

    all_nodes = {**base_nodes, **new_nodes}
    all_edges = [edge for edge in [*base_edges.values(), *new_edges.values()]
                 if edge["id"] not in held]
    triples = {(e["source"], e["relation"], e["target"]) for e in all_edges}
    if len(triples) != len(all_edges):
        raise ValueError("duplicate relationship in review projection")
    adjacency = {node_id: set() for node_id in all_nodes}
    for edge in all_edges:
        if edge["source"] not in all_nodes or edge["target"] not in all_nodes:
            raise ValueError("review projection contains a missing endpoint")
        adjacency[edge["source"]].add(edge["target"])
        adjacency[edge["target"]].add(edge["source"])

    batches = []
    initialized = set()
    for package in PACKAGES:
        edges = sorted((e for e in new_edges.values() if e["work_package"] == package),
                       key=lambda edge: edge["id"])
        endpoints = {edge[key] for edge in edges for key in ("source", "target")}
        created = endpoints & (set(new_nodes) - initialized)
        previous = endpoints & initialized
        source_ids = {source_id for edge in edges for source_id in edge["source_ids"]}
        source_ids |= {source_id for node_id in created for source_id in new_nodes[node_id]["source_ids"]}
        if not source_ids <= set(sources):
            raise ValueError("batch references a missing candidate source")
        counts = {"sources": len(source_ids), "new_nodes": len(created), "edges": len(edges)}
        if any(counts[key] > LIMITS[key] for key in LIMITS):
            raise ValueError(f"{package} exceeds review batch limits: {counts}")
        batches.append({
            "work_package": package,
            "scope": "review-only; not an approved writer patch",
            "edge_ids": [edge["id"] for edge in edges],
            "new_node_ids": sorted(created),
            "existing_baseline_reference_ids": sorted(endpoints & set(base_nodes)),
            "previous_batch_reference_ids": sorted(previous),
            "source_ids": sorted(source_ids),
            "counts": counts,
        })
        initialized |= created
    if initialized != set(new_nodes):
        raise ValueError("candidate contains a new node unused by every review batch")

    a_owned = {node_id for node_id, owner in ownership["node_owners"].items() if owner == "A"}
    if not a_owned <= set(base_nodes):
        raise ValueError("A ownership references an unknown baseline node")
    a_owned |= set(new_nodes)
    seen = set()
    components = []
    for start in sorted(all_nodes):
        if start in seen:
            continue
        pending, component = [start], set()
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            component.add(current)
            pending.extend(adjacency[current] - seen)
        components.append({"node_ids": sorted(component), "node_count": len(component),
                           "a_owned_node_ids": sorted(component & a_owned),
                           "a_owned_node_count": len(component & a_owned)})
    components.sort(key=lambda component: (-component["node_count"], component["node_ids"]))
    return {
        "schema_version": 1,
        "plan_id": "topic-a-review-batches-20261201",
        "scope": "review-only; not a public graph, approved patch, or import authorization",
        "candidate_id": candidate["candidate_id"],
        "candidate_sha256": digest(candidate),
        "baseline_sha256": baseline_sha256,
        "evidence_holds_sha256": holds_sha256,
        "ownership_sha256": ownership_sha256,
        "approval": False,
        "clinical_approval": False,
        "publishable": False,
        "approved_writer_patch": False,
        "database_writes": 0,
        "model_requests": 0,
        "limits_per_batch": dict(LIMITS),
        "batches": batches,
        "review_projection": {
            "scope": "in-memory undirected connectivity audit; not a public graph",
            "node_count": len(all_nodes),
            "edge_count": len(all_edges),
            "edge_ids": sorted(edge["id"] for edge in all_edges),
            "withheld_edge_ids": sorted(held),
            "withheld_node_description_ids": sorted(description_holds),
            "a_owned_node_count": len(a_owned),
            "a_zero_degree_node_ids": sorted(node_id for node_id in a_owned if not adjacency[node_id]),
            "component_count": len(components),
            "components_with_a": sum(bool(c["a_owned_node_ids"]) for c in components),
            "components": components,
            "edges_added_for_connectivity": 0,
        },
        "blockers": [
            {"id": "candidate-needs-review", "status": "unresolved",
             "detail_zh": "候選節點與關係仍待審核；本計劃不升級任何審核或發布狀態。"},
            {"id": "live-export-not-verified", "status": "unresolved",
             "detail_zh": "尚未核對正式圖譜匯出與固定 Git 基線，不得直接匯入。"},
            {"id": "writer-reference-resolution-not-live-verified", "status": "unresolved",
             "detail_zh": "Writer 的既有與跨批參照處理仍須核對修復、驗證與實際部署；本工具沒有判定線上修復完成。"},
            {"id": "drug-products-separate-review", "status": "unresolved",
             "detail_zh": "DrugProduct 欄位及許可狀態更新須另行審查；本批使用注意不是商品更新或台灣核准證明。"},
            {"id": "live-rollback-not-verified", "status": "unresolved",
             "detail_zh": "尚未執行正式資料庫小批匯入與回復驗證；不可將記憶體投影當作線上回復成功。"},
        ],
    }


def build():
    candidate, _, report, _ = builder.build()
    baseline, baseline_hash = builder.read(builder.BASELINE)
    ownership, ownership_hash = builder.read(builder.OWNERSHIP)
    holds, holds_hash = builder.read(HOLDS)
    plan = make_plan(candidate, baseline, ownership, holds, baseline_sha256=baseline_hash,
                     holds_sha256=holds_hash, ownership_sha256=ownership_hash)
    if plan["candidate_sha256"] != report["candidate_sha256"]:
        raise ValueError("review plan candidate differs from builder output")
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write only the fixed local review plan JSON")
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("review planning exceeded 15 seconds")))
    signal.alarm(15)
    plan = build()
    if args.write:
        OUTPUT.write_text(json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"scope": plan["scope"], "candidate_sha256": plan["candidate_sha256"],
                      "batches": len(plan["batches"]), "database_writes": 0,
                      "written": str(OUTPUT) if args.write else None}, ensure_ascii=False))


if __name__ == "__main__":
    main()
