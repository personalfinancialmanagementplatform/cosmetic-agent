#!/usr/bin/env python3
"""Validate and idempotently apply a small reviewed BlinkKGv1 patch.

Dry-run is the default. Writes require --apply and an exact patch-id
acknowledgement. The patch stays inside the BlinkKGv1 namespace and every
public edge must carry approved evidence metadata.
Existing endpoints may be declared as read-only, approved references with exact
property preconditions. A pending endpoint additionally requires an explicit,
patch-only evidence review and a full property/label snapshot; its global review
status is never changed. CLI writes require a matching offline recovery receipt;
the separate recovery tool handles new-only committed batches.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
from datetime import date
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlsplit


ALLOWED_TYPES = {
    "SkinConcern": "SkinConcern",
    "Symptom": "Symptom",
    "Trigger": "Trigger",
    "CareNeed": "CareNeed",
    "SafetyWarning": "SafetyWarning",
    "Function": "Function",
    "Ingredient": "Ingredient",
    "DrugActiveIngredient": "DrugActive",
}
ALLOWED_RELATIONS = {
    "HAS_FUNCTION",
    "HAS_SYMPTOM",
    "HAS_TRIGGER",
    "RELEVANT_TO_CARE",
    "REQUIRES_CAUTION",
    "REQUIRES_FUNCTION",
    "SUPPORTS_NEED",
}
APPROVED_STATUSES = {"verified", "official-regulatory"}
SAFE_TOKEN = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
REFERENCE_STRING_PROPERTIES = {
    "name", "review_status", "publication_status", "kg_id", "entity_type",
    "display_name", "normalized_name", "reviewed_at", "reviewed_by",
    "knowledge_patch_id", "knowledge_patch_sha256",
}
REFERENCE_LIST_PROPERTIES = {"aliases", "source_ids"}
REFERENCE_REVIEW_FIELDS = {
    "scope", "reference_id", "reviewed_by", "reviewed_at", "source_ids",
    "source_locator", "evidence_reference", "expected_properties_sha256",
    "expected_labels", "edge_ids",
}


def patch_fingerprint(data: dict[str, Any]) -> str:
    """Return the writer's canonical whole-patch digest without external access."""
    return hashlib.sha256(json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _provenance(record: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    sources = {str(item["id"]): item for item in data["sources"]}
    return {
        "reviewed_at": str(data["reviewed_at"]),
        "reviewed_by": data["reviewed_by"],
        "knowledge_patch_id": str(data["patch_id"]),
        "knowledge_patch_sha256": patch_fingerprint(data),
        "evidence_urls": [sources[value]["url"] for value in record["source_ids"]],
        "evidence_titles": [sources[value]["title"] for value in record["source_ids"]],
    }


def node_properties(node: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """Pure expected persisted properties for a node from an already validated patch.

    Neo4j does not store null-valued properties, so omit top-level None values.
    The returned dictionary, including list fields, is independent of the input.
    """
    props = deepcopy(node)
    props.update(
        kg_id=node["id"], entity_type=node["type"], display_name=node["name"],
        normalized_name=str(node["name"]).casefold(), review_status="verified",
        **_provenance(node, data),
    )
    return {field: value for field, value in props.items() if value is not None}


def edge_properties(edge: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """Pure expected persisted edge properties; no status or schema inference."""
    props = deepcopy(edge)
    props.update(kg_edge_id=edge["id"], **_provenance(edge, data))
    return {field: value for field, value in props.items() if value is not None}


def reference_properties_fingerprint(properties: dict[str, Any]) -> str:
    """Hash a complete properties(n) snapshot, not a projected field whitelist.

    Callers must retain missing properties as missing: inserting null placeholders
    changes this digest. It protects unrelated fields on a cross-owner reference.
    """
    return patch_fingerprint(properties)


def _validate_reference_review(reference: dict[str, Any],
                               source_ids: set[str] | None = None) -> dict[str, Any]:
    review = reference.get("reference_review")
    ref_id = reference["id"]
    if not isinstance(review, dict) or set(review) != REFERENCE_REVIEW_FIELDS:
        raise ValueError(f"reference {ref_id} requires a complete patch-only reference_review")
    if review["scope"] != "patch-reference-only" or review["reference_id"] != ref_id:
        raise ValueError(f"reference {ref_id} review scope or identity mismatch")
    if (not isinstance(review["reviewed_by"], str)
            or not review["reviewed_by"].startswith("AI evidence review:")
            or not review["reviewed_by"].removeprefix("AI evidence review:").strip()):
        raise ValueError(f"reference {ref_id} must identify AI evidence review, not clinical approval")
    try:
        if not isinstance(review["reviewed_at"], str):
            raise ValueError("review date must be a string")
        date.fromisoformat(review["reviewed_at"])
    except ValueError as error:
        raise ValueError(f"reference {ref_id} requires an ISO review date") from error
    for field in ("source_locator", "evidence_reference"):
        if not isinstance(review[field], str) or not review[field].strip():
            raise ValueError(f"reference {ref_id} review requires {field}")
    for field in ("source_ids", "edge_ids"):
        value = review[field]
        if (not isinstance(value, list) or not value
                or not all(isinstance(item, str) and item.strip() and item == item.strip() for item in value)
                or len(set(value)) != len(value)):
            raise ValueError(f"reference {ref_id} review requires unique nonempty {field}")
    if source_ids is not None and set(review["source_ids"]) - source_ids:
        raise ValueError(f"reference {ref_id} review cites an unknown source")
    digest = review["expected_properties_sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError(f"reference {ref_id} review requires a full properties SHA256")
    labels = review["expected_labels"]
    if (not isinstance(labels, list) or not labels
            or not all(isinstance(label, str) and SAFE_TOKEN.fullmatch(label) for label in labels)
            or len(set(labels)) != len(labels)
            or "BlinkKGv1" not in labels
            or set(labels) & set(ALLOWED_TYPES.values()) != {ALLOWED_TYPES[reference["type"]]}):
        raise ValueError(f"reference {ref_id} review requires exact namespace/type labels")
    expected = reference["expected_properties"]
    if (expected.get("review_status") != "needs-review"
            or expected.get("entity_type") != reference["type"]
            or not expected.get("source_ids")):
        raise ValueError(f"reference {ref_id} patch-only review requires pending identity and original sources")
    return review


def validate_reference_identity(reference: dict[str, Any], actual: dict[str, Any],
                                labels: list[str] | None = None) -> None:
    """Check an already validated reference without changing any existing data."""
    ref_id = reference["id"]
    if not isinstance(actual, dict) or actual.get("id") != ref_id:
        raise ValueError(f"reference {ref_id} identity mismatch")
    if "kg_id" in actual and actual["kg_id"] != ref_id:
        raise ValueError(f"reference {ref_id} kg_id mismatch")
    expected_type = reference["type"]
    if labels is None:
        if actual.get("type") != expected_type:
            raise ValueError(f"reference {ref_id} type mismatch")
    elif (not isinstance(labels, list) or "BlinkKGv1" not in labels
          or ALLOWED_TYPES[expected_type] not in labels
          or set(labels) & set(ALLOWED_TYPES.values()) != {ALLOWED_TYPES[expected_type]}):
        raise ValueError(f"reference {ref_id} label/type mismatch")
    for field in ("type", "entity_type"):
        if field in actual and actual[field] != expected_type:
            raise ValueError(f"reference {ref_id} {field} mismatch")
    if "reference_review" in reference:
        review = _validate_reference_review(reference)
        if actual.get("review_status") != "needs-review":
            raise ValueError(f"reference {ref_id} patch-only review no longer matches pending status")
        if labels is None or sorted(labels) != sorted(review["expected_labels"]):
            raise ValueError(f"reference {ref_id} full label snapshot mismatch")
        if reference_properties_fingerprint(actual) != review["expected_properties_sha256"]:
            raise ValueError(f"reference {ref_id} full property snapshot mismatch")
    elif actual.get("review_status") not in APPROVED_STATUSES | {"approved"}:
        raise ValueError(f"reference {ref_id} is not approved")
    if "publication_status" in actual and actual["publication_status"] != "published":
        raise ValueError(f"reference {ref_id} is not published")
    for field, expected in reference["expected_properties"].items():
        if field not in actual or type(actual[field]) is not type(expected) or actual[field] != expected:
            raise ValueError(f"reference {ref_id} expected property mismatch: {field}")


def validate(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("patch must be an object")
    patch_id = str(data.get("patch_id") or "").strip()
    reviewed_at = str(data.get("reviewed_at") or "").strip()
    if not patch_id:
        raise ValueError("patch_id is required")
    date.fromisoformat(reviewed_at)
    if data.get("review_status") != "approved" or not isinstance(data.get("reviewed_by"), str) or not data["reviewed_by"].strip():
        raise ValueError("patch requires review_status=approved and reviewed_by")

    def records(key: str, limit: int, *, optional: bool = False) -> list[dict[str, Any]]:
        value = data.get(key, [] if optional else None)
        if not isinstance(value, list) or len(value) > limit or not all(isinstance(item, dict) for item in value):
            raise ValueError(f"{key} must be an object array with at most {limit} records")
        ids = [item.get("id") for item in value]
        if any(not isinstance(item, str) or not item.strip() or item != item.strip() for item in ids):
            raise ValueError("all sources, nodes, and edges require stable string ids")
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate source, node, or edge id")
        return value

    sources = records("sources", 20)
    nodes = records("nodes", 50)
    edges = records("edges", 100)
    existing_refs = records("existing_node_references", 50, optional=True)
    if not sources or not (nodes or existing_refs):
        raise ValueError("a patch requires sources and nodes or existing references")
    source_ids = {item["id"] for item in sources}
    node_ids = {item["id"] for item in nodes}
    reference_ids = {item["id"] for item in existing_refs}
    if node_ids & reference_ids:
        raise ValueError("new nodes overlap existing node references")
    for ref in existing_refs:
        if set(ref) not in ({"id", "type", "expected_properties"},
                            {"id", "type", "expected_properties", "reference_review"}):
            raise ValueError(f"reference {ref['id']} has unsupported fields")
        if not isinstance(ref["type"], str) or ref["type"] not in ALLOWED_TYPES:
            raise ValueError(f"reference {ref['id']} has unsupported type")
        expected = ref["expected_properties"]
        if (not isinstance(expected, dict) or not {"name", "review_status"} <= set(expected)
                or set(expected) - REFERENCE_STRING_PROPERTIES - REFERENCE_LIST_PROPERTIES):
            raise ValueError(f"reference {ref['id']} requires allowed expected_properties")
        for field, value in expected.items():
            if field in REFERENCE_STRING_PROPERTIES:
                valid = isinstance(value, str) and bool(value.strip())
            else:
                valid = (isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)
                         and len(set(value)) == len(value))
            if not valid:
                raise ValueError(f"reference {ref['id']} has invalid expected property: {field}")
        if "reference_review" in ref:
            _validate_reference_review(ref, source_ids)
        elif expected["review_status"] not in APPROVED_STATUSES | {"approved"}:
            raise ValueError(f"reference {ref['id']} is not approved")
        if "publication_status" in expected and expected["publication_status"] != "published":
            raise ValueError(f"reference {ref['id']} is not published")
        if "kg_id" in expected and expected["kg_id"] != ref["id"]:
            raise ValueError(f"reference {ref['id']} kg_id mismatch")
        if "entity_type" in expected and expected["entity_type"] != ref["type"]:
            raise ValueError(f"reference {ref['id']} entity_type mismatch")
    endpoint_ids = node_ids | reference_ids

    def references(record: dict[str, Any]) -> None:
        refs = record.get("source_ids")
        if (not isinstance(refs, list) or not refs or
                not all(isinstance(ref, str) for ref in refs) or
                len(set(refs)) != len(refs) or set(refs) - source_ids):
            raise ValueError(f"{record['id']} has invalid source_ids")

    for source in sources:
        url = str(source.get("url") or "")
        try:
            parsed = urlsplit(url)
            valid = parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password
        except ValueError:
            valid = False
        if not valid or any(char.isspace() for char in url):
            raise ValueError(f"source {source['id']} requires an https URL without credentials")
        if not str(source.get("title") or "").strip():
            raise ValueError(f"source {source['id']} requires a title")
    for node in nodes:
        if str(node.get("type") or "") not in ALLOWED_TYPES:
            raise ValueError(f"unsupported node type: {node.get('type')}")
        if not isinstance(node.get("name"), str) or not node["name"].strip():
            raise ValueError(f"node {node['id']} requires a name")
        if "aliases" in node and (not isinstance(node["aliases"], list) or not all(isinstance(alias, str) and alias.strip() for alias in node["aliases"])):
            raise ValueError(f"node {node['id']} has invalid aliases")
        if node.get("review_status", "verified") not in APPROVED_STATUSES | {"approved"}:
            raise ValueError(f"node {node['id']} is not approved")
        references(node)
    semantic_edges: set[tuple[str, str, str]] = set()
    for edge in edges:
        relation = str(edge.get("relation") or "")
        if relation not in ALLOWED_RELATIONS or not SAFE_TOKEN.fullmatch(relation):
            raise ValueError(f"unsupported relation: {relation}")
        if str(edge.get("source") or "") not in endpoint_ids or str(edge.get("target") or "") not in endpoint_ids:
            raise ValueError(f"edge {edge['id']} references a missing node")
        if str(edge.get("evidence_status") or "") not in APPROVED_STATUSES:
            raise ValueError(f"edge {edge['id']} is not approved")
        if edge.get("review_status", "verified") not in APPROVED_STATUSES | {"approved"}:
            raise ValueError(f"edge {edge['id']} is not approved")
        references(edge)
        identity = (edge["source"], relation, edge["target"])
        if identity in semantic_edges:
            raise ValueError(f"duplicate semantic edge: {identity}")
        semantic_edges.add(identity)
        for field in ("evidence_reference", "source_locator"):
            if not str(edge.get(field) or "").strip():
                raise ValueError(f"edge {edge['id']} requires {field}")
    used_endpoints = {edge[field] for edge in edges for field in ("source", "target")}
    if reference_ids - used_endpoints:
        raise ValueError("existing node references must be used by patch edges")
    for ref in existing_refs:
        if "reference_review" in ref:
            incident_ids = {edge["id"] for edge in edges
                            if ref["id"] in (edge["source"], edge["target"])}
            if set(ref["reference_review"]["edge_ids"]) != incident_ids:
                raise ValueError(f"reference {ref['id']} review must cover exactly this patch's incident edges")
    summary = {
        "patch_id": patch_id,
        "reviewed_at": reviewed_at,
        "source_count": len(sources),
        "node_count": len(nodes),
        "edge_count": len(edges),
    }
    if existing_refs:
        summary["existing_node_reference_count"] = len(existing_refs)
    return summary


def apply(data: dict[str, Any]) -> None:
    validate(data)  # Reject before importing/configuring any database client.
    from app.repositories.knowledge_graph_repository import KnowledgeGraphRepository

    patch_id = str(data["patch_id"])
    patch_hash = patch_fingerprint(data)
    graph = KnowledgeGraphRepository.from_env()
    try:
        with graph.session() as session:
            with session.begin_transaction() as transaction:
                existing_refs = data.get("existing_node_references", [])
                if existing_refs:
                    matched = {ref["id"]: [] for ref in existing_refs}
                    result = transaction.run(
                        """
                        UNWIND $ids AS reference_id
                        MATCH (n:BlinkKGv1)
                        WHERE n.id = reference_id OR n.kg_id = reference_id
                        RETURN reference_id, properties(n) AS properties, labels(n) AS labels
                        LIMIT $maximum_matches
                        """,
                        ids=list(matched), maximum_matches=2 * len(matched) + 1,
                    )
                    for row in result:
                        if row["reference_id"] not in matched:
                            raise RuntimeError("unexpected existing node reference returned")
                        matched[row["reference_id"]].append(row)
                    for ref in existing_refs:
                        rows = matched[ref["id"]]
                        if len(rows) != 1:
                            raise RuntimeError(f"reference {ref['id']} must match exactly one existing node")
                        try:
                            validate_reference_identity(ref, rows[0]["properties"], rows[0]["labels"])
                        except ValueError as error:
                            raise RuntimeError(str(error)) from error
                foreign = transaction.run(
                    """
                    UNWIND $ids AS requested_id
                    MATCH (n:BlinkKGv1)
                    WHERE (n.id = requested_id OR n.kg_id = requested_id)
                      AND (coalesce(n.id, '') <> requested_id
                        OR coalesce(n.kg_id, requested_id) <> requested_id
                        OR coalesce(n.knowledge_patch_id, '') <> $patch_id
                        OR coalesce(n.knowledge_patch_sha256, '') <> $patch_hash)
                    RETURN collect(requested_id) AS ids
                    """,
                    ids=[str(node["id"]) for node in data["nodes"]],
                    patch_id=patch_id,
                    patch_hash=patch_hash,
                ).single()
                if foreign and foreign["ids"]:
                    raise RuntimeError(f"refusing to overwrite existing nodes: {foreign['ids']}")

                conflicts = transaction.run(
                    """
                    UNWIND $edges AS edge
                    MATCH (s:BlinkKGv1)-[r]->(t:BlinkKGv1)
                    WHERE (r.kg_edge_id = edge.id AND
                           (coalesce(r.knowledge_patch_id, '') <> $patch_id OR
                            coalesce(r.knowledge_patch_sha256, '') <> $patch_hash))
                       OR (s.id = edge.source AND t.id = edge.target AND type(r) = edge.relation
                           AND coalesce(r.kg_edge_id, '') <> edge.id)
                    RETURN collect(edge.id) AS ids
                    """,
                    edges=data["edges"], patch_id=patch_id, patch_hash=patch_hash,
                ).single()
                if conflicts and conflicts["ids"]:
                    raise RuntimeError(f"refusing conflicting existing edges: {conflicts['ids']}")

                for node_type, label in ALLOWED_TYPES.items():
                    rows = []
                    for node in data["nodes"]:
                        if node["type"] != node_type:
                            continue
                        rows.append({"id": node["id"], "props": node_properties(node, data)})
                    if not rows:
                        continue
                    query = f"""
                    UNWIND $rows AS row
                    MERGE (n:BlinkKGv1:{label} {{id: row.id}})
                    SET n += row.props
                    RETURN count(n) AS written
                    """
                    written = transaction.run(query, rows=rows).single()
                    if not written or written["written"] != len(rows):
                        raise RuntimeError(f"node write count mismatch for {node_type}; refusing partial batch")

                for relation in sorted(ALLOWED_RELATIONS):
                    rows = []
                    for edge in data["edges"]:
                        if edge["relation"] != relation:
                            continue
                        rows.append(
                            {
                                "id": edge["id"],
                                "source": edge["source"],
                                "target": edge["target"],
                                "props": edge_properties(edge, data),
                            }
                        )
                    if not rows:
                        continue
                    query = f"""
                    UNWIND $rows AS row
                    MATCH (s:BlinkKGv1 {{id: row.source}}), (t:BlinkKGv1 {{id: row.target}})
                    MERGE (s)-[r:{relation} {{kg_edge_id: row.id}}]->(t)
                    SET r += row.props
                    RETURN count(r) AS written
                    """
                    written = transaction.run(query, rows=rows).single()
                    if not written or written["written"] != len(rows):
                        raise RuntimeError(f"edge write count mismatch for {relation}; refusing partial batch")
                transaction.commit()
    finally:
        graph.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--acknowledge-patch", default="")
    parser.add_argument("--recovery-receipt", type=Path)
    args = parser.parse_args()

    data = json.loads(args.patch.read_text(encoding="utf-8"))
    summary = validate(data)
    if args.apply:
        if args.acknowledge_patch != summary["patch_id"]:
            raise ValueError("--acknowledge-patch must exactly match patch_id")
        if args.recovery_receipt is None:
            raise ValueError("prepare --recovery-receipt before applying a new-only batch")
        from recover_reviewed_knowledge_patch import read_json, validate_receipt, validate_config
        receipt = validate_receipt(read_json(args.recovery_receipt))
        if receipt["patch_sha256"] != patch_fingerprint(data):
            raise ValueError("recovery receipt does not match the reviewed patch")
        from dotenv import load_dotenv

        root = Path(__file__).resolve().parents[1]
        load_dotenv(root / ".env")
        validate_config(receipt, {key: os.getenv(key, "") for key in
                                ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE")})
        apply(data)
        summary["applied"] = True
    else:
        summary["applied"] = False
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
