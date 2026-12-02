#!/usr/bin/env python3
"""Render guarded, single-transaction Aura Query scripts without connecting.

The operator must select the receipt's exact instance/database and arrange an
exclusive writer window. These scripts cannot authenticate a server hostname.
Every apply is new-only; a repeat is blocked rather than silently overwriting.
See https://neo4j.com/docs/cypher-manual/current/subqueries/call-subquery/ and
https://neo4j.com/docs/cypher-manual/current/clauses/foreach/ for Cypher syntax.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import re

import apply_reviewed_knowledge_patch as writer
import recover_reviewed_knowledge_patch as recovery

KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def literal(value):
    """Encode data as a Cypher literal; never interpolate executable input."""
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) in (int, float):
        if type(value) is float and not math.isfinite(value):
            raise ValueError("non-finite value")
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ",".join(literal(item) for item in value) + "]"
    if isinstance(value, dict):
        if any(not isinstance(key, str) or not KEY.fullmatch(key) for key in value):
            raise ValueError("unsupported Cypher property key")
        return "{" + ",".join(key + ":" + literal(value[key]) for key in sorted(value)) + "}"
    raise ValueError("unsupported Cypher literal")


def property_map(value):
    if not isinstance(value, dict) or any(item is None or isinstance(item, dict) for item in value.values()):
        raise ValueError("expected actual flat, non-null Neo4j properties")
    for item in value.values():
        if isinstance(item, list):
            if any(type(part) not in (str, int, float, bool) for part in item):
                raise ValueError("nested or null property list")
            if len({type(part) for part in item}) > 1:
                raise ValueError("mixed property list")
        elif type(item) not in (str, int, float, bool):
            raise ValueError("unsupported Neo4j property")
    literal(value)
    return value


def reference_images(patch, export_rows):
    """Require a bounded complete namespace export; keep every reference field."""
    if not isinstance(export_rows, list) or not export_rows:
        raise ValueError("complete pre-import export required")
    counts = Counter(row.get("kind") for row in export_rows if isinstance(row, dict))
    if set(counts) - {"node", "edge"} or sum(counts.values()) != len(export_rows) or any(n >= 2001 for n in counts.values()):
        raise ValueError("invalid or truncated pre-import export")
    nodes = {}
    edges = []
    for row in export_rows:
        props = property_map(row.get("record"))
        if row["kind"] == "edge":
            edges.append(props)
            continue
        labels = row.get("labels")
        node_id = props.get("id")
        if (not isinstance(node_id, str) or not node_id or node_id in nodes
                or not isinstance(labels, list) or len(labels) != len(set(labels))
                or "BlinkKGv1" not in labels):
            raise ValueError("invalid, duplicate, or foreign exported node")
        nodes[node_id] = {"id": node_id, "labels": sorted(labels), "properties": props}
    new_ids = {node["id"] for node in patch["nodes"]}
    if any(n["id"] in new_ids or n["properties"].get("kg_id") in new_ids
           or n["properties"].get("knowledge_patch_id") == patch["patch_id"] for n in nodes.values()):
        raise ValueError("new node or batch already exists in export")
    new_edge_ids = {edge["id"] for edge in patch["edges"]}
    triples = {(edge["source"], edge["relation"], edge["target"]) for edge in patch["edges"]}
    if any(edge.get("id") in new_edge_ids or edge.get("kg_edge_id") in new_edge_ids
           or edge.get("knowledge_patch_id") == patch["patch_id"]
           or (edge.get("source"), edge.get("relation"), edge.get("target")) in triples for edge in edges):
        raise ValueError("edge or batch already exists in export")
    images = []
    for ref in patch.get("existing_node_references", []):
        image = nodes.get(ref["id"])
        if image is None:
            raise ValueError(f"missing reference {ref['id']}")
        writer.validate_reference_identity(ref, image["properties"], image["labels"])
        images.append(deepcopy(image))
    return images


def _header(receipt, operation):
    target = json.dumps(receipt["target"], ensure_ascii=True, sort_keys=True)
    return (f"// {operation}: select and verify this exact target in Aura Query: {target}\n"
            "// Exclusive writer window required; no retries after an unknown outcome.\n"
            f"// Receipt SHA256: {receipt['receipt_sha256']}\nCYPHER 25\n")


def _payload(receipt, refs):
    return {"patch_id": receipt["patch"]["patch_id"], "patch_sha256": receipt["patch_sha256"],
            "nodes": receipt["nodes"], "edges": receipt["edges"], "references": refs,
            "node_ids": [n["id"] for n in receipt["nodes"]],
            "edge_ids": [e["id"] for e in receipt["edges"]]}


APPLY_GUARD = """
WITH p,
  NOT EXISTS { MATCH (n) WHERE n.id IN p.node_ids OR n.kg_id IN p.node_ids
               OR n.knowledge_patch_id = p.patch_id }
  AND NOT EXISTS { MATCH ()-[r]->() WHERE r.id IN p.edge_ids OR r.kg_edge_id IN p.edge_ids
                   OR r.knowledge_patch_id = p.patch_id }
  AND all(ref IN p.references WHERE
      COUNT { MATCH (n) WHERE n.id = ref.id OR n.kg_id = ref.id } = 1
      AND COUNT { MATCH (n:BlinkKGv1) WHERE n.id = ref.id
          AND properties(n) = ref.properties AND size(labels(n)) = size(ref.labels)
          AND all(label IN labels(n) WHERE label IN ref.labels) } = 1)
  AND all(edge IN p.edges WHERE NOT EXISTS {
      MATCH (s)-[r]->(t) WHERE (s.id = edge.source OR s.kg_id = edge.source)
        AND (t.id = edge.target OR t.kg_id = edge.target) AND type(r) = edge.relation
  }) AS ready
"""


def render_apply(receipt, refs, *, inspect=False):
    p = _payload(receipt, refs)
    query = _header(receipt, "inspect" if inspect else "apply") + "WITH " + literal(p) + " AS p\n" + APPLY_GUARD
    if inspect:
        return query + "RETURN p.patch_id AS patch_id, p.patch_sha256 AS patch_sha256, ready, 0 AS database_writes;\n"
    for label in sorted({label for n in receipt["nodes"] for label in n["labels"] if label != "BlinkKGv1"}):
        # Labels originate only from the fixed writer allowlist, not arbitrary text.
        if label not in writer.ALLOWED_TYPES.values():
            raise ValueError("unsupported node label")
        query += (f"FOREACH (row IN CASE WHEN ready THEN [n IN p.nodes WHERE {literal(label)} IN n.labels] ELSE [] END |\n"
                  f"  CREATE (n:BlinkKGv1:{label}) SET n = row.properties)\n")
    query += "WITH p, ready\n"
    count_names = []
    for i, relation in enumerate(sorted({e["relation"] for e in receipt["edges"]})):
        if relation not in writer.ALLOWED_RELATIONS:
            raise ValueError("unsupported relation")
        count_name = f"created_edges_{i}"
        count_names.append(count_name)
        query += f"""CALL (p, ready) {{
  UNWIND CASE WHEN ready THEN [e IN p.edges WHERE e.relation = {literal(relation)}] ELSE [] END AS row
  MATCH (s:BlinkKGv1 {{id:row.source}}), (t:BlinkKGv1 {{id:row.target}})
  CREATE (s)-[r:{relation}]->(t) SET r = row.properties
  RETURN count(r) AS {count_name}
}}
"""
    summed = " + ".join(count_names) or "0"
    query += f"""WITH p, ready, CASE WHEN ready THEN size(p.nodes) ELSE 0 END AS nodes_written,
     {summed} AS edges_written
RETURN p.patch_id AS patch_id, p.patch_sha256 AS patch_sha256,
       CASE WHEN ready THEN 'applied' ELSE 'blocked' END AS state,
       nodes_written, edges_written, nodes_written + edges_written AS database_writes,
       1 / CASE WHEN NOT ready OR (nodes_written = size(p.nodes) AND edges_written = size(p.edges))
                THEN 1 ELSE 0 END AS exact_count_guard;
"""
    return query


def render_rollback(receipt):
    p = _payload(receipt, [])
    query = _header(receipt, "rollback") + "WITH " + literal(p) + " AS p\n"
    query += f"""CALL (p) {{
  MATCH (n) WHERE n.id IN p.node_ids OR n.kg_id IN p.node_ids OR n.knowledge_patch_id = p.patch_id
  WITH n LIMIT {len(p['nodes']) + 1}
  RETURN collect(n) AS batch_nodes
}}
CALL (p) {{
  MATCH (s)-[r]->(t) WHERE r.id IN p.edge_ids OR r.kg_edge_id IN p.edge_ids OR r.knowledge_patch_id = p.patch_id
  WITH s,r,t LIMIT {len(p['edges']) + 1}
  RETURN collect({{entity:r, source:s, target:t}}) AS batch_edges
}}
WITH p, batch_nodes, batch_edges,
  size(batch_nodes) = 0 AND size(batch_edges) = 0 AS absent,
  size(batch_nodes) = size(p.nodes) AND size(batch_edges) = size(p.edges)
  AND all(expected IN p.nodes WHERE single(n IN batch_nodes WHERE
      properties(n) = expected.properties AND size(labels(n)) = size(expected.labels)
      AND all(label IN labels(n) WHERE label IN expected.labels)))
  AND all(expected IN p.edges WHERE single(actual IN batch_edges WHERE
      properties(actual.entity) = expected.properties AND type(actual.entity) = expected.relation
      AND actual.source.id = expected.source AND actual.target.id = expected.target
      AND 'BlinkKGv1' IN labels(actual.source) AND 'BlinkKGv1' IN labels(actual.target)))
  AND NOT EXISTS {{ MATCH (n)-[r]-() WHERE n IN batch_nodes
      AND NOT r IN [edge IN batch_edges | edge.entity] }} AS ready
WITH p, absent, ready, batch_nodes, [edge IN batch_edges | edge.entity] AS relationships,
     size(batch_nodes) AS node_count, size(batch_edges) AS edge_count
FOREACH (r IN CASE WHEN ready AND NOT absent THEN relationships ELSE [] END | DELETE r)
FOREACH (n IN CASE WHEN ready AND NOT absent THEN batch_nodes ELSE [] END | DELETE n)
RETURN p.patch_id AS patch_id, p.patch_sha256 AS patch_sha256,
       CASE WHEN absent THEN 'absent' WHEN ready THEN 'recovered' ELSE 'blocked' END AS state,
       CASE WHEN ready AND NOT absent THEN node_count ELSE 0 END AS nodes_removed,
       CASE WHEN ready AND NOT absent THEN edge_count ELSE 0 END AS edges_removed,
       CASE WHEN ready AND NOT absent THEN node_count + edge_count ELSE 0 END AS database_writes;
"""
    return query


def render_bundle(patch, receipt, export_rows):
    writer.validate(patch)
    recovery.validate_receipt(receipt)
    if receipt["patch"] != patch or receipt["patch_sha256"] != writer.patch_fingerprint(patch):
        raise ValueError("patch does not match recovery receipt")
    if not receipt["nodes"] and not receipt["edges"]:
        raise ValueError("nothing to import")
    for row in receipt["nodes"] + receipt["edges"]:
        property_map(row["properties"])
    refs = reference_images(patch, export_rows)
    return {"apply": render_apply(receipt, refs), "rollback": render_rollback(receipt),
            "inspect": render_apply(receipt, refs, inspect=True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("export", type=Path)
    parser.add_argument("--output-directory", required=True, type=Path)
    args = parser.parse_args()
    scripts = render_bundle(*(recovery.read_json(path) for path in (args.patch, args.receipt, args.export)))
    args.output_directory.mkdir(parents=True, exist_ok=False)
    for operation, script in scripts.items():
        if len(script.encode()) > recovery.MAX_BYTES:
            raise ValueError("rendered script exceeds 2 MiB")
        (args.output_directory / f"{operation}.cypher").write_text(script, encoding="utf-8")
    print(json.dumps({"state": "rendered-offline", "operations": sorted(scripts), "database_writes": 0}))


if __name__ == "__main__":
    main()
