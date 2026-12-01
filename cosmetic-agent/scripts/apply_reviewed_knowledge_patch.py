#!/usr/bin/env python3
"""Validate and idempotently apply a small reviewed BlinkKGv1 patch.

Dry-run is the default. Writes require --apply and an exact patch-id
acknowledgement. The patch stays inside the BlinkKGv1 namespace and every
public edge must carry approved evidence metadata.
"""

from __future__ import annotations

import argparse
import hashlib
from datetime import date
import json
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

    def records(key: str, limit: int) -> list[dict[str, Any]]:
        value = data.get(key)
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
    if not sources or not nodes:
        raise ValueError("a patch requires sources and nodes")
    source_ids = {item["id"] for item in sources}
    node_ids = {item["id"] for item in nodes}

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
        if str(edge.get("source") or "") not in node_ids or str(edge.get("target") or "") not in node_ids:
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
    return {
        "patch_id": patch_id,
        "reviewed_at": reviewed_at,
        "source_count": len(sources),
        "node_count": len(nodes),
        "edge_count": len(edges),
    }


def apply(data: dict[str, Any]) -> None:
    validate(data)  # Reject before importing/configuring any database client.
    from app.repositories.knowledge_graph_repository import KnowledgeGraphRepository

    patch_id = str(data["patch_id"])
    reviewed_at = str(data["reviewed_at"])
    patch_hash = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
    sources_by_id = {str(item["id"]): item for item in data["sources"]}
    graph = KnowledgeGraphRepository.from_env()
    try:
        with graph.session() as session:
            with session.begin_transaction() as transaction:
                foreign = transaction.run(
                    """
                    MATCH (n:BlinkKGv1)
                    WHERE n.id IN $ids
                      AND (coalesce(n.knowledge_patch_id, '') <> $patch_id
                        OR coalesce(n.knowledge_patch_sha256, '') <> $patch_hash)
                    RETURN collect(n.id) AS ids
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
                        props = dict(node)
                        props.update(
                            kg_id=node["id"],
                            entity_type=node_type,
                            display_name=node["name"],
                            normalized_name=str(node["name"]).casefold(),
                            review_status="verified",
                            reviewed_at=reviewed_at,
                            reviewed_by=data["reviewed_by"],
                            knowledge_patch_id=patch_id,
                            knowledge_patch_sha256=patch_hash,
                            evidence_urls=[sources_by_id[value]["url"] for value in node["source_ids"]],
                            evidence_titles=[sources_by_id[value]["title"] for value in node["source_ids"]],
                        )
                        rows.append({"id": node["id"], "props": props})
                    if not rows:
                        continue
                    query = f"""
                    UNWIND $rows AS row
                    MERGE (n:BlinkKGv1:{label} {{id: row.id}})
                    SET n += row.props
                    """
                    transaction.run(query, rows=rows).consume()

                for relation in sorted(ALLOWED_RELATIONS):
                    rows = []
                    for edge in data["edges"]:
                        if edge["relation"] != relation:
                            continue
                        props = dict(edge)
                        props.update(
                            kg_edge_id=edge["id"],
                            reviewed_at=reviewed_at,
                            reviewed_by=data["reviewed_by"],
                            knowledge_patch_id=patch_id,
                            knowledge_patch_sha256=patch_hash,
                            evidence_urls=[sources_by_id[value]["url"] for value in edge["source_ids"]],
                            evidence_titles=[sources_by_id[value]["title"] for value in edge["source_ids"]],
                        )
                        rows.append(
                            {
                                "id": edge["id"],
                                "source": edge["source"],
                                "target": edge["target"],
                                "props": props,
                            }
                        )
                    if not rows:
                        continue
                    query = f"""
                    UNWIND $rows AS row
                    MATCH (s:BlinkKGv1 {{id: row.source}}), (t:BlinkKGv1 {{id: row.target}})
                    MERGE (s)-[r:{relation} {{kg_edge_id: row.id}}]->(t)
                    SET r += row.props
                    """
                    transaction.run(query, rows=rows).consume()
                transaction.commit()
    finally:
        graph.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--acknowledge-patch", default="")
    args = parser.parse_args()

    data = json.loads(args.patch.read_text(encoding="utf-8"))
    summary = validate(data)
    if args.apply:
        if args.acknowledge_patch != summary["patch_id"]:
            raise ValueError("--acknowledge-patch must exactly match patch_id")
        from dotenv import load_dotenv

        root = Path(__file__).resolve().parents[1]
        load_dotenv(root / ".env")
        apply(data)
        summary["applied"] = True
    else:
        summary["applied"] = False
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
