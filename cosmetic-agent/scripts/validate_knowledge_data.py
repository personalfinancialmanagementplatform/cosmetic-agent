#!/usr/bin/env python3
"""Strict offline JSON Schema + graph integrity validation, without app imports.

Requires tooling-only jsonschema==4.23.0; never installs dependencies itself.
Audit/legacy JSON receives syntax checks; v2 graph artifacts receive the full
schema, reference, count and input-provenance checks. No clinical approval.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import signal
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "data/knowledge_graph/schema/knowledge_graph.schema.json"
REPORT = ROOT / "data/knowledge_audits/schema_validation_2026-12-01.json"
MAX_BYTES = 10 * 1024 * 1024


def read_json(path):
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON object key: " + key)
            result[key] = value
        return result
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("JSON artifact exceeds bounded validation size")
    value = json.loads(raw, object_pairs_hook=unique_object,
                       parse_constant=lambda token: (_ for _ in ()).throw(ValueError("non-finite JSON value")))
    return value, hashlib.sha256(raw).hexdigest()


def semantic_errors(document, root=ROOT):
    errors = []
    for collection in ("nodes", "edges", "sources"):
        records = document[collection]
        ids = [record["id"] for record in records]
        if len(ids) != len(set(ids)):
            errors.append(collection + ": duplicate identifiers")
        if any(identifier != identifier.strip() for identifier in ids):
            errors.append(collection + ": surrounding whitespace in identifiers")
        count_key = {"nodes": "node_count", "edges": "edge_count", "sources": "source_count"}[collection]
        if document["metadata"].get(count_key) != len(records):
            errors.append("metadata: " + count_key + " disagrees with records")
    nodes = {node["id"] for node in document["nodes"]}
    sources = {source["id"] for source in document["sources"]}
    triples = set()
    for edge in document["edges"]:
        if edge["source"] not in nodes or edge["target"] not in nodes:
            errors.append("edge endpoint missing: " + edge["id"])
        triple = (edge["source"], edge["relation"], edge["target"])
        if triple in triples:
            errors.append("duplicate semantic edge: " + edge["id"])
        triples.add(triple)
    for record in document["nodes"] + document["edges"]:
        if set(record["source_ids"]) - sources:
            errors.append("source reference missing: " + record["id"])
        if record.get("evidence_status") in {"verified", "official-regulatory"} and not record["source_ids"]:
            errors.append("approved evidence lacks source identifiers: " + record["id"])
    for source in document["sources"]:
        for ref in source["references"]:
            try:
                parsed = urlsplit(ref["url"])
                valid = parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
            except ValueError:
                valid = False
            if not valid:
                errors.append("unsafe source URL: " + source["id"])
    metadata = document["metadata"]
    relative = metadata.get("source_path", "")
    source_path = (root / relative).resolve()
    if not relative or not source_path.is_relative_to(root.resolve()) or not source_path.is_file():
        errors.append("source provenance path unavailable or outside data workspace")
    else:
        _, digest = read_json(source_path)
        if digest != metadata.get("source_sha256"):
            errors.append("source provenance hash changed")
    origin = metadata.get("origin_metadata", {})
    if origin.get("publication_status") == "candidate-only":
        if origin.get("review_status") != "needs-review" or origin.get("reviewer") is not None:
            errors.append("candidate review state was promoted")
        if any(edge.get("evidence_status") != "needs-review" for edge in document["edges"]):
            errors.append("candidate edges must remain pending")
        baseline = root / "data/knowledge_graph/v1/knowledge_map.json"
        if hashlib.sha256(baseline.read_bytes()).hexdigest() != origin.get("baseline_sha256"):
            errors.append("candidate baseline hash changed")
    return errors


def validate_all():
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError:
        raise RuntimeError("Tooling dependency jsonschema==4.23.0 is unavailable; validation was not completed") from None
    schema, schema_hash = read_json(SCHEMA)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    paths = sorted(set((ROOT / "data/knowledge_graph").rglob("*.json"))
                   | set((ROOT / "data/knowledge_audits").glob("*.json"))
                   | set((ROOT / "data/knowledge_patches").glob("*.json"))
                   | {ROOT.parent / "frontend/public/knowledge-demo/bundle.json"})
    if len(paths) > 100:
        raise ValueError("artifact count exceeds the offline validation budget")
    syntax_count, results, failures = 0, [], []
    for path in paths:
        if path == REPORT:
            continue
        relative = str(path.relative_to(ROOT.parent))
        try:
            document, digest = read_json(path)
            syntax_count += 1
            if not path.is_relative_to(ROOT / "data/knowledge_graph/v2"):
                continue
            issues = ["/".join(str(part) for part in error.absolute_path) + ": " + error.message
                      for error in validator.iter_errors(document)]
            if not issues:
                issues.extend(semantic_errors(document))
            entry = {"path": relative, "sha256": digest, "status": "passed" if not issues else "failed", "errors": issues,
                     "nodes": len(document.get("nodes", [])), "edges": len(document.get("edges", [])),
                     "sources": len(document.get("sources", []))}
            results.append(entry)
            failures.extend(relative + ": " + issue for issue in issues)
        except (ValueError, KeyError, TypeError) as exc:
            failures.append(relative + ": " + str(exc))
    expected = 1 + len(list((ROOT / "data/knowledge_graph/v2/candidates").glob("*.json")))
    if len(results) != expected or expected < 3:
        failures.append("expected main graph and both normalized candidate graphs were not all validated")
    return {"status": "passed" if not failures else "failed", "validation_scope": "format-and-referential-integrity-not-clinical-approval",
            "schema_sha256": schema_hash, "validator": "jsonschema " + importlib.metadata.version("jsonschema"),
            "strict_json_files": syntax_count, "normalized_graphs": results, "failures": failures,
            "unresolved_sources_are_explicit_not_fabricated": True, "network_requests": 0, "model_requests": 0, "database_writes": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("offline validation exceeded 15 seconds")))
    signal.alarm(15)
    report = validate_all()
    if args.write_report:
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
