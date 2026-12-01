#!/usr/bin/env python3
"""Normalize the local graph without changing the pinned v1 or any database.

Default is an offline plan. --write writes the fixed v2 main/candidate artifacts
and cleanup audit; it never overwrites pinned v1 or reviewed candidate inputs.
Nonempty differences are retained, not interpreted as bad medical knowledge.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from knowledge_data_sources import reconciled_source_catalog, public_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# This repository module and its package initializer are pure stdlib; reuse the
# actual lookup normalization without importing the audit or demo generators.
from app.repositories.knowledge_seed_repository import normalize_lookup
INPUT = ROOT / "data/knowledge_graph/v1/knowledge_map.json"
OUTPUT = ROOT / "data/knowledge_graph/v2/knowledge_map.normalized.json"
REPORT = ROOT / "data/knowledge_audits/data_cleanup_result_2026-12-01.json"
CANDIDATES = (
    "symptom_enrichment_candidate_2026-11-30.json",
    "seborrheic_cleansing_candidate_2026-12-01.json",
    "topic_a_enrichment_candidate_2026-12-01.json",
)
NODE_FIELDS = ("id", "type", "name", "description", "aliases", "source_ids", "review_status", "publication_status", "reviewed_at")
EDGE_FIELDS = ("id", "source", "target", "relation", "source_ids", "evidence_status", "evidence_reference", "source_locator", "reviewed_at")


def empty(value):
    return value is None or value == [] or value == {} or isinstance(value, str) and not value.strip()


def normalize_record(record, kind, changes):
    identifier = record.get("id") or record.get("kg_id" if kind == "node" else "kg_edge_id")
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError(f"nonempty {kind} has no stable identifier; review before cleanup")

    def note(action, field, **details):
        changes.append({"record_kind": kind, "record_id": identifier, "action": action, "field": field, **details})

    merged = deepcopy(record)
    nested = merged.pop("properties", {})
    if not isinstance(nested, dict):
        raise ValueError("properties must be an object; cannot safely normalize")
    conflicts = {}
    for key, value in nested.items():
        if key in merged:
            if merged[key] == value:
                note("removed_equal_properties_mirror", "properties." + key)
            else:
                conflicts[key] = value
                note("retained_distinct_properties_value", "properties." + key)
        else:
            merged[key] = value
            note("promoted_properties_only_value", "properties." + key)
    if conflicts:
        merged["properties"] = conflicts
    mirrors = {"kg_id": "id", "entity_type": "type", "display_name": "name"} if kind == "node" else {
        "kg_edge_id": "id", "source_id": "source", "target_id": "target",
        "label_zh": "relation_label", "label": "relation_label",
    }
    for alias, canonical in mirrors.items():
        if alias not in merged:
            continue
        if canonical not in merged and canonical in (NODE_FIELDS if kind == "node" else EDGE_FIELDS):
            merged[canonical] = merged.pop(alias)
            note("canonicalized_field_name", alias, canonical=canonical)
        elif merged.get(canonical) == merged[alias]:
            del merged[alias]
            note("removed_equal_field_alias", alias, canonical=canonical)
    fields = NODE_FIELDS if kind == "node" else EDGE_FIELDS
    result, attributes = {}, {}
    for field, value in merged.items():
        if empty(value) and field not in {"aliases", "source_ids"}:
            note("removed_empty_field", field)
            continue
        if field in fields:
            result[field] = value
        else:
            attributes[field] = value
    for field in ("id", "type", "name") if kind == "node" else ("id", "source", "target", "relation"):
        if not isinstance(result.get(field), str) or not result[field].strip():
            raise ValueError(f"{identifier} is missing required {field}")
        if result[field] != result[field].strip():
            raise ValueError(f"{identifier} has whitespace in identity/display fields; review before rewriting")
    for field in (["aliases", "source_ids"] if kind == "node" else ["source_ids"]):
        values = result.get(field, [])
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            raise ValueError(f"{identifier}.{field} must be a string list")
        seen = {normalize_lookup(result["name"])} if field == "aliases" else set()
        cleaned = []
        for value in values:
            text = value.strip()
            key = normalize_lookup(text) if field == "aliases" else text
            if not key or key in seen:
                note("removed_redundant_alias" if field == "aliases" else "removed_redundant_source_id", field, value=value)
                continue
            seen.add(key)
            cleaned.append(text)
            if text != value:
                note("trimmed_list_value", field, value=value)
        result[field] = cleaned
    result["attributes"] = attributes
    return result


def normalize(snapshot, source_hash, catalog, *, source_path="data/knowledge_graph/v1/knowledge_map.json"):
    if snapshot.get("metadata", {}).get("schema_version") == "2.0":
        return deepcopy(snapshot), {"already_normalized": True, "events": [], "database_writes": 0}
    changes, normalized = [], {"nodes": [], "edges": []}
    for plural, kind in (("nodes", "node"), ("edges", "edge")):
        seen = {}
        for record in snapshot.get(plural, []):
            if not isinstance(record, dict):
                raise ValueError("graph records must be objects")
            if not record or all(empty(value) for value in record.values()):
                changes.append({"record_kind": kind, "action": "removed_empty_record"})
                continue
            result = normalize_record(record, kind, changes)
            if result["id"] in seen:
                if seen[result["id"]] != result:
                    raise ValueError("conflicting duplicate ID requires review, not automatic deletion")
                changes.append({"record_kind": kind, "record_id": result["id"], "action": "removed_equal_duplicate_record"})
                continue
            seen[result["id"]] = result
            normalized[plural].append(result)
    node_ids = {node["id"] for node in normalized["nodes"]}
    triples = set()
    for edge in normalized["edges"]:
        if edge["source"] not in node_ids or edge["target"] not in node_ids:
            raise ValueError("dangling endpoint requires review; no record was written")
        triple = (edge["source"], edge["relation"], edge["target"])
        if triple in triples:
            raise ValueError("different IDs share an edge identity; reconcile evidence before merging")
        triples.add(triple)
    source_ids = {source for record in normalized["nodes"] + normalized["edges"] for source in record["source_ids"]}
    sources = []
    for identifier in sorted(source_ids):
        references = []
        seen_references = set()
        for ref in catalog.get(identifier, {}).get("references", []):
            candidate = deepcopy(ref)
            candidate["title"] = candidate.get("title") or urlsplit(candidate["url"]).hostname
            # Exact duplicate references only; differing provenance stays intact.
            identity = json.dumps(candidate, sort_keys=True, ensure_ascii=False)
            if identity not in seen_references:
                seen_references.add(identity)
                references.append(candidate)
        sources.append({"id": identifier, "references": references,
                        "resolution_status": "linked" if references else "unresolved"})
    original_metadata = deepcopy(snapshot.get("metadata", {}))
    reported = {key: original_metadata.pop(key) for key in ("node_count", "edge_count") if key in original_metadata}
    result = {"metadata": {"schema_version": "2.0", "source_path": source_path,
              "source_sha256": source_hash, "node_count": len(normalized["nodes"]), "edge_count": len(normalized["edges"]),
              "source_count": len(sources), "normalization_scope": "local-normalized-data-not-live-import-or-approval",
              "origin_metadata": original_metadata, "source_reported_counts": reported}, **normalized, "sources": sources}
    report = {"scope": "local-format-cleanup-only", "source_sha256": source_hash,
              "counts_before": {key: len(snapshot[key]) for key in ("nodes", "edges")},
              "counts_after": {key: len(result[key]) for key in ("nodes", "edges", "sources")},
              "actions": dict(Counter(event["action"] for event in changes)), "events": changes,
              "unresolved_source_ids": [source["id"] for source in sources if source["resolution_status"] == "unresolved"],
              "source_snapshot_changed": False, "database_writes": 0,
              "notes": ["No isolated or pending-review record is treated as garbage.",
                        "Omitted blank cancellation_status is unknown, not proof of a valid/non-cancelled license.",
                        "Distinct labels and properties-only values are retained in attributes; no claims approved."]}
    return result, report


def normalize_candidate(candidate, candidate_hash, source_path, baseline, baseline_hash, catalog):
    if candidate.get("baseline_sha256") != baseline_hash:
        raise ValueError("candidate baseline changed; reconcile before formatting")
    if candidate.get("review_status") != "needs-review" or candidate.get("reviewer") is not None:
        raise ValueError("candidate normalization cannot invent or replace an approval")
    identifier = candidate.get("candidate_id", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", identifier):
        raise ValueError("candidate identifier must be a safe stable token")
    baseline_nodes = {node["id"]: node for node in baseline["nodes"]}
    existing = candidate["existing_node_ids"]
    if any(node_id not in baseline_nodes for node_id in existing):
        raise ValueError("candidate context node is missing from the baseline")
    nodes = [deepcopy(baseline_nodes[node_id]) for node_id in existing]
    for node in candidate["proposed_nodes"]:
        if node["id"] in baseline_nodes:
            raise ValueError("proposed node already exists; review before merging")
        if node.get("review_status", "needs-review") != "needs-review":
            raise ValueError("candidate node cannot be promoted during normalization")
        nodes.append({**deepcopy(node), "review_status": "needs-review", "publication_status": "draft"})
    existing_edges = {(edge["source"], edge["relation"], edge["target"]) for edge in baseline["edges"]}
    existing_ids = {edge["id"] for edge in baseline["edges"]}
    for edge in candidate["proposed_edges"]:
        if edge.get("evidence_status") != "needs-review":
            raise ValueError("candidate edge cannot be promoted during normalization")
        if edge["id"] in existing_ids or (edge["source"], edge["relation"], edge["target"]) in existing_edges:
            raise ValueError("candidate edge duplicates a baseline identity")
    sources = deepcopy(catalog)
    for source in candidate["sources"]:
        if not public_url(source["url"]):
            raise ValueError("candidate source requires a public HTTPS URL")
        sources.setdefault(source["id"], {"references": []})["references"].append({
            "url": source["url"], "title": source["title"], "observed_in": source_path,
            "verification_scope": "candidate-source-reference-not-publication-approval"})
    scoped = {"metadata": {"candidate_id": identifier, "baseline_sha256": baseline_hash,
              "review_status": "needs-review", "publication_status": "candidate-only", "reviewer": None,
              "existing_node_ids": existing, "proposed_node_ids": [node["id"] for node in candidate["proposed_nodes"]],
              "proposed_edge_ids": [edge["id"] for edge in candidate["proposed_edges"]]},
              "nodes": nodes, "edges": deepcopy(candidate["proposed_edges"])}
    return normalize(scoped, candidate_hash, sources, source_path=source_path)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    raw = INPUT.read_bytes()
    if len(raw) > 10 * 1024 * 1024:
        raise ValueError("offline input exceeds 10 MiB limit")
    digest = hashlib.sha256(raw).hexdigest()
    snapshot = json.loads(raw)
    catalog, _ = reconciled_source_catalog(snapshot, digest)
    normalized, report = normalize(snapshot, digest, catalog)
    candidate_outputs = []
    for filename in CANDIDATES:
        path = ROOT / "data/knowledge_audits" / filename
        candidate_raw = path.read_bytes()
        candidate = json.loads(candidate_raw)
        source_path = str(path.relative_to(ROOT))
        candidate_hash = hashlib.sha256(candidate_raw).hexdigest()
        document = normalize_candidate(candidate, candidate_hash, source_path, snapshot, digest, catalog)
        target = OUTPUT.parent / "candidates" / (candidate["candidate_id"] + ".json")
        candidate_outputs.append((target, document))
    report["candidate_outputs"] = [{"path": str(path.relative_to(ROOT)), "node_count": len(data["nodes"]),
        "edge_count": len(data["edges"]), "review_status": "needs-review", "source_sha256": data["metadata"]["source_sha256"]}
        for path, data in candidate_outputs]
    encoded = json.dumps(normalized, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    report["normalized_sha256"] = hashlib.sha256(encoded.encode()).hexdigest()
    if args.write:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(encoded, encoding="utf-8")
        for target, document in candidate_outputs:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"written": args.write, "counts": report["counts_after"], "actions": report["actions"],
                      "unresolved_sources": report["unresolved_source_ids"], "database_writes": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
