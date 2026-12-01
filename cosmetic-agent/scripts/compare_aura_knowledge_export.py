#!/usr/bin/env python3
"""Compare a bounded Aura Query JSON export offline; never approve or import it."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import signal

import build_topic_a_candidate as builder

ROW_SENTINEL = 2001
MAX_BYTES = 2 * 1024 * 1024
APPROVED = {"verified", "approved", "official-regulatory"}


def compare(rows, baseline, candidate):
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected nonempty Aura table JSON array")
    if any(not isinstance(row, dict) or row.get("kind") not in {"node", "edge"}
           or not isinstance(row.get("record"), dict)
           or not isinstance(row.get("labels"), list) for row in rows):
        raise ValueError("unexpected Aura row shape")
    kinds = Counter(row["kind"] for row in rows)
    if any(count >= ROW_SENTINEL for count in kinds.values()):
        raise ValueError("export reached sentinel; completeness cannot be established")
    entities, sources, all_nodes = {}, {}, {}
    edges = []
    for row in rows:
        record = row["record"]
        if row["kind"] == "edge":
            edges.append(record)
            continue
        node_id = record.get("id")
        if not isinstance(node_id, str) or not node_id.strip() or node_id in all_nodes:
            raise ValueError("missing or duplicate node identity")
        if "BlinkKGv1" not in row["labels"]:
            raise ValueError("node is outside selected namespace")
        all_nodes[node_id] = record
        target = sources if "EvidenceSource" in row["labels"] else entities
        target[node_id] = record
    triples = set()
    edge_ids = set()
    for edge in edges:
        if edge.get("source") not in all_nodes or edge.get("target") not in all_nodes:
            raise ValueError("orphan edge in export")
        triple = (edge["source"], edge.get("relation"), edge["target"])
        if not isinstance(triple[1], str) or not triple[1] or triple in triples:
            raise ValueError("missing or duplicate semantic relationship")
        triples.add(triple)
        edge_id = edge.get("id") or edge.get("kg_edge_id")
        if edge_id:
            if edge_id in edge_ids:
                raise ValueError("duplicate edge identity")
            edge_ids.add(edge_id)
    base_nodes = {n["id"]: n for n in baseline["nodes"]}
    base_triples = {(e["source"], e["relation"], e["target"]) for e in baseline["edges"]}
    graph_triples = {t for t in triples if t[0] in entities and t[2] in entities}
    refs = set(candidate["existing_node_ids"])
    shared_refs = refs & set(entities)
    changes = []
    for node_id in sorted(set(base_nodes) & set(entities)):
        fields = [field for field in ("type", "name", "review_status", "source_ids")
                  if entities[node_id].get(field) != base_nodes[node_id].get(field)]
        if fields:
            changes.append({"id": node_id, "fields": fields})
    return {
        "scope": "offline comparison of UI-selected public knowledge fields; not a restorable DB backup",
        "candidate_approval": "unchanged; user demo confirmation does not promote evidence metadata",
        "live_entity_count": len(entities),
        "live_evidence_source_count": len(sources),
        "live_relationship_count_including_source_links": len(edges),
        "live_entity_relationship_count": len(graph_triples),
        "live_relation_counts": dict(sorted(Counter(e["relation"] for e in edges).items())),
        "baseline_entity_count": len(base_nodes),
        "baseline_relationship_count": len(base_triples),
        "missing_baseline_node_ids": sorted(set(base_nodes) - set(entities)),
        "extra_live_node_ids": sorted(set(entities) - set(base_nodes)),
        "missing_baseline_relationships": [list(t) for t in sorted(base_triples - graph_triples)],
        "extra_live_relationships": [list(t) for t in sorted(graph_triples - base_triples)],
        "shared_node_field_differences": changes,
        "missing_candidate_reference_ids": sorted(refs - set(entities)),
        "unapproved_candidate_reference_ids": sorted(i for i in shared_refs
                                                    if entities[i].get("review_status") not in APPROVED),
        "candidate_references_without_explicit_published_status": sorted(i for i in shared_refs
                                                                         if entities[i].get("publication_status") != "published"),
        "new_candidate_identity_collisions": sorted({n["id"] for n in candidate["proposed_nodes"]} & set(all_nodes)),
        "live_entity_review_status_counts": dict(sorted(Counter(str(n.get("review_status")) for n in entities.values()).items())),
        "live_entity_publication_status_counts": dict(sorted(Counter(str(n.get("publication_status")) for n in entities.values()).items())),
        "deployment_target_alignment_verified": False,
        "live_restore_verified": False,
        "import_ready": False,
        "database_writes": 0,
        "model_requests": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--checked-at", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New local audit report; never overwrite")
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("comparison exceeded 10 seconds")))
    signal.alarm(10)
    with args.export.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("export exceeds 2 MiB cap")
    baseline, baseline_hash = builder.read(builder.BASELINE)
    candidate, candidate_hash = builder.read(builder.CANDIDATE)
    if candidate["baseline_sha256"] != baseline_hash:
        raise ValueError("candidate baseline is stale")
    report = compare(json.loads(raw), baseline, candidate)
    report.update(schema_version=1, checked_at=args.checked_at.isoformat(),
                  input_sha256=hashlib.sha256(raw).hexdigest(), baseline_sha256=baseline_hash,
                  candidate_sha256=candidate_hash)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    print(json.dumps({"report": str(args.output), "entities": report["live_entity_count"],
                      "missing_candidate_references": len(report["missing_candidate_reference_ids"]),
                      "import_ready": False, "database_writes": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
