#!/usr/bin/env python3
"""Prepare and verify recovery of a new-only graph patch; offline by default.

Recovery refuses partial batches, changed properties/labels, and later incoming
or outgoing relationships. It never modifies referenced existing nodes. A
confirmed exclusive-writer window is still required for live execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
from urllib.parse import urlsplit

import apply_reviewed_knowledge_patch as writer

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 10


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def make_receipt(data, host, database, *, port=7687, scheme="neo4j+s"):
    writer.validate(data)
    if (not isinstance(host, str) or not host.strip() or host != host.strip()
            or any(c in host for c in "/@?# ")
            or not isinstance(database, str) or not database.strip() or database != database.strip()):
        raise ValueError("explicit host and database required")
    if type(port) is not int or not 1 <= port <= 65535 or scheme not in {"neo4j+s", "bolt+s", "neo4j", "bolt"}:
        raise ValueError("valid explicit endpoint required")
    if scheme in {"neo4j", "bolt"} and host.lower() not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("remote recovery requires verified TLS")
    receipt = {
        "format": "blink-new-only-recovery-v1",
        "target": {"host": host.lower(), "port": port, "scheme": scheme, "database": database},
        "patch": data,
        "patch_sha256": writer.patch_fingerprint(data),
        "nodes": [{"id": n["id"], "labels": sorted(["BlinkKGv1", writer.ALLOWED_TYPES[n["type"]]]),
                   "properties": writer.node_properties(n, data)} for n in data["nodes"]],
        "edges": [{"id": e["id"], "source": e["source"], "target": e["target"],
                   "relation": e["relation"], "properties": writer.edge_properties(e, data)} for e in data["edges"]],
        "scope": "new-only patch; no existing-node edits, whole-database restore, or approval promotion",
    }
    receipt["receipt_sha256"] = _digest(receipt)
    # Freeze nested structures independently of the caller's editable patch.
    return json.loads(json.dumps(receipt, ensure_ascii=False, allow_nan=False))


def validate_receipt(receipt):
    if not isinstance(receipt, dict):
        raise ValueError("receipt must be an object")
    try:
        target = receipt["target"]
        rebuilt = make_receipt(receipt["patch"], target["host"], target["database"], port=target["port"], scheme=target["scheme"])
    except (KeyError, TypeError) as error:
        raise ValueError("invalid recovery receipt") from error
    if receipt != rebuilt:
        raise ValueError("recovery receipt changed; refusing to trust editable after-images")
    return receipt


def validate_config(receipt, config):
    validate_receipt(receipt)
    if any(not config.get(key) for key in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE")):
        raise ValueError("explicit Neo4j connection and database required")
    uri = urlsplit(config["NEO4J_URI"])
    effective_port = uri.port if uri.port is not None else 7687
    if (uri.scheme not in {"neo4j+s", "bolt+s", "neo4j", "bolt"}
            or uri.username or uri.password or uri.path not in {"", "/"} or uri.query or uri.fragment
            or uri.hostname != receipt["target"]["host"]
            or effective_port != receipt["target"]["port"] or uri.scheme != receipt["target"]["scheme"]
            or config["NEO4J_DATABASE"] != receipt["target"]["database"]):
        raise ValueError("connection does not match recovery target")
    uri.port  # Validate malformed ports without connecting.
    if uri.scheme in {"neo4j", "bolt"} and uri.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("remote recovery requires verified TLS")


def _inspect(transaction, receipt):
    params = {"patch_id": receipt["patch"]["patch_id"]}
    nodes = list(transaction.run("""
        MATCH (n)
        WHERE n.id IN $ids OR n.kg_id IN $ids OR n.knowledge_patch_id = $patch_id
        RETURN elementId(n) AS element_id, labels(n) AS labels, properties(n) AS properties
        LIMIT $cap
        """, ids=[n["id"] for n in receipt["nodes"]], cap=len(receipt["nodes"]) + 1, **params))
    edges = list(transaction.run("""
        MATCH (s)-[r]->(t)
        WHERE r.id IN $ids OR r.kg_edge_id IN $ids OR r.knowledge_patch_id = $patch_id
        RETURN elementId(r) AS element_id, properties(r) AS properties,
               s.id AS source, t.id AS target, type(r) AS relation,
               labels(s) AS source_labels, labels(t) AS target_labels
        LIMIT $cap
        """, ids=[e["id"] for e in receipt["edges"]], cap=len(receipt["edges"]) + 1, **params))
    if not nodes and not edges:
        return "absent", [], []
    if len(nodes) != len(receipt["nodes"]) or len(edges) != len(receipt["edges"]):
        raise ValueError("partial, duplicate, or unexpected batch; nothing will be removed")
    expected_nodes = {n["id"]: n for n in receipt["nodes"]}
    seen = set()
    for node in nodes:
        node_id = node["properties"].get("id")
        expected = expected_nodes.get(node_id)
        if (not expected or node_id in seen or sorted(node["labels"]) != expected["labels"]
                or _digest(node["properties"]) != _digest(expected["properties"])):
            raise ValueError("node identity, labels or properties changed; refusing recovery")
        seen.add(node_id)
    expected_edges = {e["id"]: e for e in receipt["edges"]}
    seen = set()
    for edge in edges:
        edge_id = edge["properties"].get("kg_edge_id")
        expected = expected_edges.get(edge_id)
        if (not expected or edge_id in seen
                or any(edge[field] != expected[field] for field in ("source", "target", "relation"))
                or "BlinkKGv1" not in edge["source_labels"] or "BlinkKGv1" not in edge["target_labels"]
                or _digest(edge["properties"]) != _digest(expected["properties"])):
            raise ValueError("edge identity, endpoints or properties changed; refusing recovery")
        seen.add(edge_id)
    # Include every relationship type and namespace so later work cannot be erased.
    attached = list(transaction.run("""
        MATCH (n)-[r]-()
        WHERE elementId(n) IN $node_elements
        RETURN DISTINCT elementId(r) AS element_id LIMIT $cap
        """, node_elements=[n["element_id"] for n in nodes], cap=len(edges) + 1))
    if {r["element_id"] for r in attached} - {e["element_id"] for e in edges}:
        raise ValueError("later relationships depend on this batch; recover dependent batches first")
    return "ready", nodes, edges


def recover(receipt, config, *, execute=False, driver_factory=None):
    validate_config(receipt, config)
    if driver_factory is None:
        from neo4j import GraphDatabase
        driver_factory = GraphDatabase.driver
    with driver_factory(config["NEO4J_URI"], auth=(config["NEO4J_USER"], config["NEO4J_PASSWORD"]),
                        max_connection_pool_size=1, max_transaction_retry_time=0,
                        connection_timeout=TIMEOUT, connection_acquisition_timeout=TIMEOUT) as driver:
        with driver.session(database=config["NEO4J_DATABASE"], default_access_mode="WRITE" if execute else "READ") as session:
            with session.begin_transaction(timeout=TIMEOUT) as transaction:
                state, nodes, edges = _inspect(transaction, receipt)
                if not execute or state == "absent":
                    return {"state": state, "database_writes": 0, "nodes": len(nodes), "edges": len(edges)}
                if edges:
                    result = transaction.run("""
                        UNWIND $rows AS row
                        MATCH (s)-[r]->(t)
                        WHERE elementId(r) = row.element_id AND properties(r) = row.properties
                          AND s.id = row.source AND t.id = row.target AND type(r) = row.relation
                          AND 'BlinkKGv1' IN labels(s) AND 'BlinkKGv1' IN labels(t)
                        DELETE r RETURN count(*) AS removed
                        """, rows=[dict(e) for e in edges]).single()
                    if not result or result["removed"] != len(edges):
                        raise ValueError("edge recovery count mismatch; rollback entire transaction")
                if nodes:
                    result = transaction.run("""
                        UNWIND $rows AS row
                        MATCH (n)
                        WHERE elementId(n) = row.element_id AND properties(n) = row.properties
                          AND size(labels(n)) = size(row.labels)
                          AND all(label IN labels(n) WHERE label IN row.labels)
                        DELETE n RETURN count(*) AS removed
                        """, rows=[dict(n) for n in nodes]).single()
                    if not result or result["removed"] != len(nodes):
                        raise ValueError("node recovery count mismatch; rollback entire transaction")
                transaction.commit()
                return {"state": "recovered", "database_writes": len(nodes) + len(edges),
                        "nodes": len(nodes), "edges": len(edges)}


def read_json(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds 2 MiB limit")
    return json.loads(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("patch", type=Path)
    prepare.add_argument("--host", required=True)
    prepare.add_argument("--database", required=True)
    prepare.add_argument("--port", type=int, default=7687)
    prepare.add_argument("--scheme", choices=["neo4j+s", "bolt+s", "neo4j", "bolt"], default="neo4j+s")
    prepare.add_argument("--output", type=Path, required=True)
    check = commands.add_parser("check")
    check.add_argument("receipt", type=Path)
    check.add_argument("--read-live", action="store_true")
    check.add_argument("--execute", action="store_true")
    check.add_argument("--acknowledge-patch", default="")
    check.add_argument("--exclusive-writer", action="store_true")
    args = parser.parse_args()
    if args.command == "prepare":
        receipt = make_receipt(read_json(args.patch), args.host, args.database, port=args.port, scheme=args.scheme)
        encoded = json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if len(encoded.encode()) > MAX_BYTES:
            raise ValueError("receipt exceeds 2 MiB limit")
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        result = {"state": "prepared-offline", "receipt_sha256": receipt["receipt_sha256"], "database_writes": 0}
    else:
        receipt = validate_receipt(read_json(args.receipt))
        if args.execute and (not args.read_live or not args.exclusive_writer
                             or args.acknowledge_patch != receipt["patch"]["patch_id"]):
            raise ValueError("execution requires live opt-in, exact patch acknowledgement and exclusive writer window")
        result = {"state": "validated-offline", "database_writes": 0}
        if args.read_live:
            from dotenv import dotenv_values
            values = dotenv_values(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
            config = {key: os.environ.get(key) or values.get(key) or ""
                      for key in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE")}
            result = recover(receipt, config, execute=args.execute)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("recovery command exceeded 20 seconds")))
    signal.alarm(20)
    try:
        main()
    finally:
        signal.alarm(0)
