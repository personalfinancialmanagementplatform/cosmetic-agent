"""Apply a reviewed exact-SKU product source patch with an explicit digest.

Default is read-only preflight. Writes use one transaction, no automatic retry,
locked baseline comparisons, a private pre-change archive and separate readback.
No model, server lifecycle, frontend or credential mutation is performed.
"""

from __future__ import annotations

import argparse
import hashlib
import html
from datetime import datetime, timezone
import json
import os
import re
from pathlib import Path

from prepare_product_source_patch import BATCH, TARGETS, fingerprint
from collect_product_sources import ENDPOINT, identity, parse_single_formula
from parse_product_disclosures import parse as parse_v2

FIELDS = {
    "source_url",
    "ingredients_disclosure_text",
    "ingredients_disclosure_source_url",
    "ingredients_disclosure_source_endpoint",
    "ingredients_disclosure_source_field",
    "ingredients_disclosure_source_sku",
    "ingredients_disclosure_sha256",
    "ingredients_disclosure_checked_at",
    "ingredients_disclosure_volume",
    "ingredients_disclosure_batch",
    "ingredients_disclosure_parse_status",
    "ingredients_inci",
    "ingredients_source_url",
    "ingredients_checked_at",
    "ingredients_evidence_level",
    "ingredients_source_sha256",
    "ingredients_reviewed_by",
    "ingredients_disclosure_variants_json",
    "ingredients_disclosure_review_reason",
}
FORMULA_FIELDS = {
    "ingredients_inci",
    "ingredients_source_url",
    "ingredients_checked_at",
    "ingredients_evidence_level",
    "ingredients_source_sha256",
    "ingredients_reviewed_by",
}
REVISION = "ingredients_source_revision"
READ_KEYS = sorted(FIELDS | {REVISION, "source_url", "name"})
READ_QUERY = """UNWIND $skus AS sku MATCH (p:Product {sku:sku})
RETURN p.sku AS sku, elementId(p) AS element_id, [key IN $keys | p[key]] AS values
ORDER BY sku
"""


def canonical(value):
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


def validate(plan):
    batch = plan["batch_id"]
    assert re.fullmatch(r"product-ingredient-sources-\d{8}(?:-r\d+)?", batch)
    version = plan.get("parser_version", 1)
    assert version in (1, 2)
    rows = plan["changes"]
    assert 1 <= len(rows) <= 1600
    assert len({r["sku"] for r in rows}) == len(rows)
    for row in rows:
        patch = row["patch"]
        assert set(patch) <= FIELDS
        assert patch["ingredients_disclosure_batch"] == batch
        source_url = patch["ingredients_disclosure_source_url"]
        if "source_url" in patch:
            evidence = row["source_identity"]
            normalize = lambda s: "".join(
                c for c in html.unescape(s).casefold() if c.isalnum()
            )
            assert not row["expected_source_url"] and patch["source_url"] == source_url
            assert (
                evidence["status"] == "exact_sku_identity"
                and evidence["sku"] == row["sku"]
            )
            assert evidence["source_url"] == source_url and evidence.get("checked_at")
            assert normalize(evidence["source_name"]) == normalize(row["name"])
        else:
            assert source_url == row["expected_source_url"]
        assert patch["ingredients_disclosure_source_sku"] == row["sku"].removeprefix(
            "OLIVEYOUNG-"
        )
        assert isinstance(patch["ingredients_disclosure_text"], str)
        assert identity({"sku": row["sku"], "source_url": source_url}) is not None
        assert patch["ingredients_disclosure_source_endpoint"] == ENDPOINT
        assert (
            patch["ingredients_disclosure_source_field"]
            == "description[prdtNotcItemCode=045].itemCont"
        )
        assert (
            hashlib.sha256(patch["ingredients_disclosure_text"].encode()).hexdigest()
            == patch["ingredients_disclosure_sha256"]
        )
        tokens, variants, reason = (
            parse_v2(patch["ingredients_disclosure_text"])
            if version == 2
            else (parse_single_formula(patch["ingredients_disclosure_text"]), [], None)
        )
        if version == 2:
            assert json.loads(patch["ingredients_disclosure_variants_json"]) == variants
            assert patch["ingredients_disclosure_review_reason"] == (reason or "")
        if patch["ingredients_disclosure_parse_status"] == "single_formula":
            assert FORMULA_FIELDS <= patch.keys()
            assert tokens is not None and patch["ingredients_inci"] == tokens
            assert patch["ingredients_source_url"] == source_url
            assert (
                patch["ingredients_source_sha256"]
                == patch["ingredients_disclosure_sha256"]
            )
            terms = {t.casefold() for t in patch["ingredients_inci"]} & TARGETS.keys()
            assert sorted(terms) == row["exact_target_terms"]
        else:
            assert patch["ingredients_disclosure_parse_status"] == (
                "variant_formulas" if variants else "needs_variant_review"
            )
            assert tokens is None
            assert not (FORMULA_FIELDS & patch.keys()) and not row["exact_target_terms"]
    return rows


def private_json(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("--env-file", required=True, type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-sha256")
    args = parser.parse_args()
    plan = json.loads(args.patch.read_text())
    batch = plan["batch_id"]
    rows = validate(plan)
    digest = fingerprint(plan)
    if args.apply:
        assert args.expected_sha256 == digest and args.archive, (
            "explicit digest/archive required"
        )
    assert (
        args.env_file.name == ".env" and args.env_file.parent.name == "cosmetic-agent"
    )
    from dotenv import dotenv_values
    from neo4j import GraphDatabase

    cfg = dotenv_values(args.env_file)
    driver = GraphDatabase.driver(
        cfg["NEO4J_URI"],
        auth=(cfg["NEO4J_USER"], cfg["NEO4J_PASSWORD"]),
        connection_timeout=10,
        connection_acquisition_timeout=10,
        max_connection_pool_size=1,
    )
    database = cfg.get("NEO4J_DATABASE") or "neo4j"
    skus = [r["sku"] for r in rows]
    try:
        with driver.session(database=database, default_access_mode="READ") as session:
            with session.begin_transaction(timeout=20) as tx:
                before = canonical(tx.run(READ_QUERY, skus=skus, keys=READ_KEYS).data())
                ingredient_rows = tx.run(
                    """
                  UNWIND $names AS name
                  MATCH (i:Ingredient {name:name}) WHERE NOT i:BlinkKGv1
                    AND i.normalized_name = toLower(name)
                  RETURN name, elementId(i) AS element_id
                """,
                    names=list(TARGETS.values()),
                ).data()
        assert len(before) == len(rows) and len({r["sku"] for r in before}) == len(
            rows
        ), "SKU missing/duplicate"
        assert len(ingredient_rows) == len(TARGETS) and len(
            {r["name"] for r in ingredient_rows}
        ) == len(TARGETS), "ingredient identity ambiguous"
        previous = {r["sku"]: r for r in before}
        for row in rows:
            properties = dict(zip(READ_KEYS, previous[row["sku"]]["values"]))
            assert properties["source_url"] == row["expected_source_url"], (
                "source URL changed"
            )
            assert properties["name"] == row["name"], "product name changed"
            assert properties["ingredients_disclosure_batch"] != batch, (
                "batch already applied; inspect receipt"
            )
        print(
            json.dumps(
                {
                    "mode": "preflight",
                    "products": len(rows),
                    "single_formula": sum(
                        "ingredients_inci" in r["patch"] for r in rows
                    ),
                    "sha256": digest,
                }
            ),
            flush=True,
        )
        if not args.apply:
            return 0
        private_json(
            args.archive / "before.json",
            {
                "patch_sha256": digest,
                "keys": READ_KEYS,
                "products": before,
                "ingredient_nodes": ingredient_rows,
            },
        )
        private_json(args.archive / "patch.json", plan)
        created_edges = []
        with driver.session(database=database) as session:
            with session.begin_transaction(timeout=60) as tx:
                # A dependent revision update takes a write lock before comparison.
                # Any mismatch raises and rolls the entire transaction back.
                locked = canonical(
                    tx.run(
                        """
                  UNWIND $skus AS sku MATCH (p:Product {sku:sku})
                  SET p.ingredients_source_revision = coalesce(p.ingredients_source_revision,0)+1
                  RETURN p.sku AS sku, elementId(p) AS element_id, [key IN $keys | p[key]] AS values
                  ORDER BY sku
                """,
                        skus=skus,
                        keys=READ_KEYS,
                    ).data()
                )
                expected_locked = canonical(before)
                rev_index = READ_KEYS.index(REVISION)
                for item in expected_locked:
                    item["values"][rev_index] = (item["values"][rev_index] or 0) + 1
                assert locked == expected_locked, (
                    "baseline changed; all writes rolled back"
                )
                count = tx.run(
                    """
                  UNWIND $rows AS row MATCH (p:Product {sku:row.sku})
                  SET p += row.patch RETURN count(p) AS count
                """,
                    rows=rows,
                ).single()["count"]
                assert count == len(rows)
                links = [
                    {
                        "sku": r["sku"],
                        "term": t,
                        "name": TARGETS[t],
                        "source_url": r["patch"]["ingredients_disclosure_source_url"],
                        "checked_at": r["patch"]["ingredients_disclosure_checked_at"],
                    }
                    for r in rows
                    for t in r["exact_target_terms"]
                ]
                created_edges = tx.run(
                    """
                  UNWIND $links AS link
                  MATCH (p:Product {sku:link.sku}), (i:Ingredient {name:link.name})
                  WHERE NOT i:BlinkKGv1 AND i.normalized_name=link.term
                    AND NOT EXISTS {
                      MATCH (p)-[:CONTAINS]->(other:Ingredient)
                      WHERE any(v IN [other.name,other.name_en,other.normalized_name]
                                WHERE toLower(trim(v)) = link.term)
                    }
                  CREATE (p)-[r:CONTAINS]->(i)
                  SET r.source_url=link.source_url, r.checked_at=link.checked_at,
                      r.evidence_level='retailer_full_ingredient_disclosure', r.source_batch=$batch
                  RETURN link.sku AS sku, link.term AS ingredient, elementId(r) AS element_id
                """,
                    links=links,
                    batch=batch,
                ).data()
                after = canonical(tx.run(READ_QUERY, skus=skus, keys=READ_KEYS).data())
                expected = canonical(expected_locked)
                patch_map = {r["sku"]: r["patch"] for r in rows}
                for item in expected:
                    patch = patch_map[item["sku"]]
                    item["values"] = [
                        patch.get(key, value)
                        for key, value in zip(READ_KEYS, item["values"])
                    ]
                assert after == expected, "transaction readback mismatch"
                private_json(
                    args.archive / "transaction-result.json",
                    {"products": after, "created_edges": created_edges},
                )
                tx.commit()
        with driver.session(database=database, default_access_mode="READ") as session:
            with session.begin_transaction(timeout=20) as tx:
                readback = canonical(
                    tx.run(READ_QUERY, skus=skus, keys=READ_KEYS).data()
                )
                edge_count = tx.run(
                    "MATCH ()-[r:CONTAINS {source_batch:$batch}]->() RETURN count(r) AS count",
                    batch=batch,
                ).single()["count"]
        assert readback == after and edge_count == len(created_edges), (
            "committed data needs inspection; do not replay"
        )
        receipt = {
            "batch_id": batch,
            "patch_sha256": digest,
            "status": "committed-and-readback-verified",
            "updated_products": len(rows),
            "complete_formula_products": sum(
                "ingredients_inci" in r["patch"] for r in rows
            ),
            "disclosure_only_products": sum(
                "ingredients_inci" not in r["patch"] for r in rows
            ),
            "variant_formula_products": sum(
                r["patch"]["ingredients_disclosure_parse_status"] == "variant_formulas"
                for r in rows
            ),
            "created_exact_contains_edges": len(created_edges),
            "created_edges_by_term": {
                t: sum(e["ingredient"] == t for e in created_edges) for t in TARGETS
            },
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "before_sha256": fingerprint(before),
            "after_sha256": fingerprint(after),
            "archive_directory": str(args.archive),
            "frontend_changed": False,
            "model_requests": 0,
        }
        private_json(args.archive / "receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False))
        return 0
    finally:
        driver.close()


if __name__ == "__main__":
    raise SystemExit(main())
