#!/usr/bin/env python3
"""Bounded public BlinkKGv1 export. Default: print an offline plan, no credentials/DB.

Live reads require --read-live --expected-host HOST --expected-database DATABASE
--version REVIEWABLE_VERSION --output NEW_FILE. Never writes Neo4j. Output is an
export candidate, not automatically a published baseline or a reviewed patch.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
from urllib.parse import urlsplit

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))
# This module contains only existing public schema constants/pure functions.
from app.services.knowledge_graph_view import ENTITY_CATEGORIES, RELATION_PRESENTATIONS

SCHEMA = "blink-public-export-v1"
APPROVED = ("approved", "verified", "official-regulatory")
NODE_FIELDS = (
    "id", "kg_id", "type", "entity_type", "name", "display_name", "name_en", "short_label",
    "description", "aliases", "source_ids", "evidence_urls", "evidence_titles",
    "review_status", "reviewed_at", "publication_status",
)
EDGE_FIELDS = (
    "id", "kg_edge_id", "label", "label_zh", "relation_label", "direction", "source_ids",
    "evidence_status", "evidence_reference", "source_locator", "evidence_urls", "evidence_titles",
    "reviewed_at", "publication_status",
)
MAX_ROWS = 2000
MAX_BYTES = 8 * 1024 * 1024


def _public_node(alias: str) -> str:
    return (f"{alias}.publication_status = 'published' AND {alias}.review_status IN $approved "
            f"AND coalesce({alias}.type, {alias}.entity_type) IN $types "
            f"AND all(label IN labels({alias}) WHERE label IN $labels)")


QUERY = f"""
CALL {{
    MATCH (n:BlinkKGv1) WHERE {_public_node('n')}
    RETURN 'node' AS kind, n{{{', '.join('.' + field for field in NODE_FIELDS)}}} AS properties
    UNION ALL
    MATCH (s:BlinkKGv1)-[r]->(t:BlinkKGv1)
    WHERE {_public_node('s')} AND {_public_node('t')}
      AND r.publication_status = 'published' AND r.evidence_status IN $approved
      AND type(r) IN $relations
    RETURN 'edge' AS kind,
      r{{{', '.join('.' + field for field in EDGE_FIELDS)},
        source: coalesce(s.id, s.kg_id), target: coalesce(t.id, t.kg_id), relation: type(r)}} AS properties
}}
RETURN kind, properties LIMIT $limit
"""


def fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def configuration(expected_host: str, expected_database: str) -> dict[str, str]:
    """Only called after explicit live-read opt-in; never searches parent .env files."""
    keys = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE")
    values = {key: os.environ.get(key, "") for key in keys}
    if not all(values.values()):
        from dotenv import dotenv_values
        canonical = dotenv_values(BACKEND_ROOT / ".env", interpolate=False)
        values = {key: values[key] or canonical.get(key, "") or "" for key in keys}
    if not all(values.values()):
        raise ValueError("required Neo4j configuration is missing (including explicit database)")
    validate_target(values, expected_host, expected_database)
    return values


def validate_target(values: dict[str, str], expected_host: str, expected_database: str) -> None:
    try:
        parsed = urlsplit(values["NEO4J_URI"])
        valid = (parsed.scheme in {"neo4j", "neo4j+s", "neo4j+ssc", "bolt", "bolt+s", "bolt+ssc"}
                 and parsed.hostname == expected_host.lower() and not parsed.username and not parsed.password
                 and parsed.path in {"", "/"} and not parsed.query and not parsed.fragment)
        parsed.port  # Reject invalid URI ports before constructing a driver.
    except ValueError:
        valid = False
    if not valid or values["NEO4J_DATABASE"] != expected_database:
        raise ValueError("Neo4j target does not match the explicitly expected host/database")


def _safe_properties(raw: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    result = {}
    for key in fields:
        value = raw.get(key)
        if value is None:
            continue
        values = value if isinstance(value, list) else [value]
        if len(values) > 100 or any(not isinstance(item, str) or len(item) > 4000 for item in values):
            raise ValueError("public property exceeds the string/list schema or size cap")
        result[key] = value
    return result


def read_snapshot(config: dict[str, str], *, expected_host: str, database: str, version: str,
                  cap: int, timeout: float, driver_factory: Any) -> dict[str, Any]:
    """One explicit read transaction; no managed transaction/retry API."""
    validate_target(config, expected_host, database)
    if not 1 <= cap <= MAX_ROWS or not 1 <= timeout <= 30 or not version.strip():
        raise ValueError("invalid read bounds or version")
    nodes, edges = [], []
    byte_count = 0
    with driver_factory(config["NEO4J_URI"], auth=(config["NEO4J_USER"], config["NEO4J_PASSWORD"]),
                        max_connection_pool_size=1, max_transaction_retry_time=0,
                        connection_timeout=timeout, connection_acquisition_timeout=timeout) as driver:
        with driver.session(database=database, default_access_mode="READ", fetch_size=100) as session:
            with session.begin_transaction(timeout=timeout) as transaction:
                result = transaction.run(QUERY, limit=cap + 1, approved=list(APPROVED),
                    types=sorted(ENTITY_CATEGORIES), relations=sorted(RELATION_PRESENTATIONS),
                    labels=sorted({"BlinkKGv1", "DrugActive", "MedicationName", "Alias", *ENTITY_CATEGORIES}))
                for number, row in enumerate(result, 1):
                    if number > cap:
                        raise ValueError("public export exceeds total row cap; no snapshot produced")
                    kind = row["kind"]
                    if kind not in {"node", "edge"}:
                        raise ValueError("unexpected export row kind")
                    fields = NODE_FIELDS if kind == "node" else (*EDGE_FIELDS, "source", "target", "relation")
                    record = _safe_properties(row["properties"], fields)
                    record["id"] = record.get("id") or record.get("kg_id" if kind == "node" else "kg_edge_id")
                    if not record["id"] or record.get("publication_status") != "published":
                        raise ValueError("export row lacks a stable ID or explicit public status")
                    if kind == "node":
                        record["type"] = record.get("type") or record.get("entity_type")
                        if record["type"] not in ENTITY_CATEGORIES or record.get("review_status") not in APPROVED:
                            raise ValueError("unapproved or unsupported public node")
                    elif record.get("relation") not in RELATION_PRESENTATIONS or record.get("evidence_status") not in APPROVED:
                        raise ValueError("unapproved or unsupported public edge")
                    byte_count += len(json.dumps(record, ensure_ascii=False).encode())
                    if byte_count > MAX_BYTES:
                        raise ValueError("public export exceeds byte cap")
                    (nodes if kind == "node" else edges).append(record)
                # Context exit rolls back this read-only transaction; there is no commit/write.
    if not nodes:
        raise ValueError("no explicitly published approved nodes; cannot freeze an empty baseline")
    node_ids = {node["id"] for node in nodes}
    if len(node_ids) != len(nodes) or len({edge["id"] for edge in edges}) != len(edges):
        raise ValueError("duplicate stable IDs in public export")
    if any(edge.get("source") not in node_ids or edge.get("target") not in node_ids for edge in edges):
        raise ValueError("public export contains an orphan edge")
    payload = {"nodes": sorted(nodes, key=lambda row: row["id"]), "edges": sorted(edges, key=lambda row: row["id"])}
    return {"metadata": {
        "dataset_id": "blink-knowledge-map", "version": version, "source_mode": "live-read-public-export-candidate",
        "exported_at": datetime.now(timezone.utc).isoformat(), "namespace": "BlinkKGv1", "schema": SCHEMA,
        "source_host": expected_host.lower(), "source_database": database, "node_count": len(nodes),
        "edge_count": len(edges), "row_count": len(nodes) + len(edges), "row_cap": cap, "byte_cap": MAX_BYTES,
        "query_timeout_seconds": timeout, "hard_timeout_seconds": timeout + 5,
        "payload_sha256": fingerprint(payload), "hash_scope": "canonical-json:{nodes,edges}",
        "public_policy": "explicit published + approved; public type/relation/label/property allowlists",
        "node_property_allowlist": list(NODE_FIELDS), "edge_property_allowlist": list(EDGE_FIELDS),
    }, **payload}


def write_new(path: Path, snapshot: dict[str, Any]) -> None:
    """Atomically link a completed same-directory temp file; never replace an existing path."""
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if len(encoded.encode()) > MAX_BYTES * 2:
        raise ValueError("formatted export exceeds output byte cap")
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=".kg-export-", delete=False) as handle:
            temp_path = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temp_path, path)  # Atomic and fails if output already exists, including symlinks.
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read-live", action="store_true")
    parser.add_argument("--expected-host")
    parser.add_argument("--expected-database")
    parser.add_argument("--version")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--max-rows", type=int, default=1000)
    parser.add_argument("--timeout-seconds", type=float, default=10)
    parser.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 1 <= args.max_rows <= MAX_ROWS or not 1 <= args.timeout_seconds <= 30:
        parser.error("max-rows must be 1..2000 and timeout-seconds must be 1..30")
    if not args.read_live:
        print(json.dumps({"mode": "offline-plan", "database_connected": False, "namespace": "BlinkKGv1", "schema": SCHEMA,
                          "row_cap": args.max_rows, "query_timeout_seconds": args.timeout_seconds,
                          "required": ["--read-live", "--expected-host", "--expected-database", "--version", "--output"]}))
        return 0
    if not all((args.expected_host, args.expected_database, args.version, args.output)):
        parser.error("live export requires expected host/database, version and a new output path")
    try:
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("output already exists")
        config = configuration(args.expected_host, args.expected_database)
        if args._worker:
            from neo4j import GraphDatabase
            snapshot = read_snapshot(config, expected_host=args.expected_host, database=args.expected_database,
                                     version=args.version, cap=args.max_rows, timeout=args.timeout_seconds,
                                     driver_factory=GraphDatabase.driver)
            print(json.dumps(snapshot, ensure_ascii=False, allow_nan=False))
            return 0
        # An isolated one-shot reader supplies a wall-clock bound even for a stalled socket/driver close.
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:], "--_worker"],
                                env={**os.environ, **config}, capture_output=True, text=True,
                                timeout=args.timeout_seconds + 5, check=False)
        if result.returncode:
            raise ValueError("bounded public read failed; no snapshot produced")
        snapshot = json.loads(result.stdout)
        write_new(args.output, snapshot)
        print(json.dumps(snapshot["metadata"], ensure_ascii=False, sort_keys=True))
        return 0
    except (Exception, KeyboardInterrupt) as error:
        # Never expose driver exceptions/URI/auth details. No automatic retry.
        category = "timeout" if isinstance(error, subprocess.TimeoutExpired) else "rejected"
        print(json.dumps({"status": category, "snapshot_written": False, "retry": False}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
