#!/usr/bin/env python3
"""Rehearse a reviewed snapshot patch entirely in memory; never connect to a DB.

Hash mode: BASELINE --hash-only
Preview: BASELINE PATCH --baseline-sha256 HASH [--output NEW_REVIEW_BUNDLE]
Hashes cover canonical JSON (UTF-8, sorted keys, compact separators).
The optional bundle contains full before/after snapshot images. It preserves
patch properties rather than simulating the live writer's added provenance
(kg_id, reviewed_by, patch hash, evidence URLs and other database properties).
An identical snapshot node is a preview no-op, not proof that a live node has
the required patch provenance. Existing-node edits need a separate migration;
snapshot rollback is not a committed database rollback implementation.
"""

from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any

try:
    from scripts.apply_reviewed_knowledge_patch import validate, validate_reference_identity
except ModuleNotFoundError:
    from apply_reviewed_knowledge_patch import validate, validate_reference_identity


MAX_INPUT_BYTES = 10 * 1024 * 1024


def fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")).hexdigest()


def _index(records: Any, kind: str) -> dict[str, dict[str, Any]]:
    if not isinstance(records, list):
        raise ValueError(f"baseline {kind} must be an array")
    result: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("id"), str) or not record["id"].strip():
            raise ValueError(f"baseline {kind} require stable ids")
        if record["id"] in result:
            raise ValueError(f"duplicate baseline {kind} id: {record['id']}")
        result[record["id"]] = record
    return result


def _merge_record(previous: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = {**previous, **deepcopy(incoming)}
    for field in ("source_ids", "aliases"):
        if field in incoming:
            merged[field] = list(dict.fromkeys([*previous.get(field, []), *incoming[field]]))
    return merged


def build_preview(baseline: dict[str, Any], patch: dict[str, Any], expected_hash: str) -> dict[str, Any]:
    """Validate the complete batch before returning a new, independent snapshot."""
    summary = validate(patch)
    if not isinstance(baseline, dict) or fingerprint(baseline) != expected_hash:
        raise ValueError("baseline hash mismatch; re-export/review before continuing")
    baseline_nodes = _index(baseline.get("nodes", []), "nodes")
    for reference in patch.get("existing_node_references", []):
        if reference["id"] not in baseline_nodes:
            raise ValueError(f"reference {reference['id']} is missing from baseline")
        validate_reference_identity(reference, baseline_nodes[reference["id"]])
    candidate = deepcopy(baseline)
    changes: dict[str, dict[str, int]] = {}
    for kind in ("sources", "nodes", "edges"):
        indexed = _index(candidate.get(kind, []), kind)
        changes[kind] = {"added": 0, "updated": 0, "unchanged": 0}
        for record in patch[kind]:
            previous = indexed.get(record["id"])
            if previous is not None:
                if kind == "nodes":
                    if fingerprint(previous) != fingerprint(record):
                        raise ValueError(f"refusing to overwrite existing nodes: {record['id']}")
                    changes[kind]["unchanged"] += 1
                    continue
                identity_fields = {"sources": ("url",), "nodes": ("type",), "edges": ("source", "relation", "target")}[kind]
                if any(previous.get(field) != record.get(field) for field in identity_fields):
                    raise ValueError(f"cannot change {kind} identity: {record['id']}")
                merged = _merge_record(previous, record)
                changes[kind]["unchanged" if merged == previous else "updated"] += 1
                indexed[record["id"]] = merged
            else:
                indexed[record["id"]] = deepcopy(record)
                changes[kind]["added"] += 1
        candidate[kind] = list(indexed.values())

    node_ids = {node["id"] for node in candidate["nodes"]}
    triples: dict[tuple[str, str, str], str] = {}
    for edge in candidate["edges"]:
        if edge.get("source") not in node_ids or edge.get("target") not in node_ids:
            raise ValueError(f"missing baseline/patch endpoint: {edge['id']}")
        identity = (edge["source"], edge.get("relation"), edge["target"])
        if identity in triples:
            raise ValueError(f"duplicate semantic edge: {triples[identity]} / {edge['id']}")
        triples[identity] = edge["id"]
    if isinstance(candidate.get("metadata"), dict):
        candidate["metadata"]["node_count"] = len(candidate["nodes"])
        candidate["metadata"]["edge_count"] = len(candidate["edges"])
    return {
        "format": "blink-reviewed-snapshot-preview-v1",
        "mode": "offline-snapshot-only",
        "baseline_sha256": expected_hash,
        "patch_sha256": fingerprint(patch),
        "after_sha256": fingerprint(candidate),
        "summary": {**summary, "changes": changes},
        "patch": deepcopy(patch),
        "before_image": deepcopy(baseline),
        "after_image": candidate,
    }


def _check_bundle(bundle: dict[str, Any]) -> None:
    # Recompute rather than trust editable hashes or an editable after-image.
    rebuilt = build_preview(bundle["before_image"], bundle["patch"], bundle["baseline_sha256"])
    if rebuilt != bundle:
        raise ValueError("review bundle changed; regenerate and review it")


def apply_preview(current: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    _check_bundle(bundle)
    current_hash = fingerprint(current)
    if current_hash == bundle["after_sha256"]:
        return deepcopy(current)  # Applying exactly the same batch twice is a no-op.
    if current_hash != bundle["baseline_sha256"]:
        raise ValueError("current snapshot diverged; refusing stale apply")
    return deepcopy(bundle["after_image"])


def rollback_preview(current: dict[str, Any], bundle: dict[str, Any]) -> dict[str, Any]:
    _check_bundle(bundle)
    current_hash = fingerprint(current)
    if current_hash == bundle["baseline_sha256"]:
        return deepcopy(current)
    if current_hash != bundle["after_sha256"]:
        raise ValueError("current snapshot diverged; refusing to erase later changes")
    return deepcopy(bundle["before_image"])


def _read(path: Path) -> Any:
    with path.open("rb") as handle:
        raw = handle.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("input exceeds 10 MiB offline limit")
    return json.loads(raw)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("patch", type=Path, nargs="?")
    parser.add_argument("--hash-only", action="store_true")
    parser.add_argument("--baseline-sha256")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    baseline = _read(args.baseline)
    if args.hash_only:
        print(fingerprint(baseline))
        return 0
    if not args.patch or not args.baseline_sha256:
        parser.error("preview requires PATCH and --baseline-sha256 from the reviewed baseline")
    bundle = build_preview(baseline, _read(args.patch), args.baseline_sha256)
    after = apply_preview(baseline, bundle)
    if apply_preview(after, bundle) != after or rollback_preview(after, bundle) != baseline:
        raise RuntimeError("offline apply/rollback rehearsal did not round-trip")
    if args.output:
        # Exclusive creation prevents overwriting snapshots, patches or old evidence.
        # Serialize first; a write failure removes only the new incomplete artifact.
        encoded = json.dumps(bundle, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        created = False
        try:
            with args.output.open("x", encoding="utf-8") as handle:
                created = True
                handle.write(encoded)
        except BaseException:
            if created:
                args.output.unlink(missing_ok=True)
            raise
    print(json.dumps({**bundle["summary"], "baseline_sha256": bundle["baseline_sha256"],
                      "after_sha256": bundle["after_sha256"], "rehearsal": "apply/reapply/rollback passed",
                      "database_written": False}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
