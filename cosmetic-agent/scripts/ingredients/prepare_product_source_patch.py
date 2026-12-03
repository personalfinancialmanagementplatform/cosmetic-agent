"""Prepare a data-only ingredient patch from cached exact-SKU disclosures."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import re
from pathlib import Path

from collect_product_sources import identity, parse_single_formula
from parse_product_disclosures import parse as parse_v2

BATCH = "product-ingredient-sources-20261203"
TARGETS = {
    "glycerin": "Glycerin",
    "hyaluronic acid": "Hyaluronic acid",
    "ceramide": "Ceramide",
}


def fingerprint(data):
    return hashlib.sha256(
        json.dumps(
            data,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def prepare(inventory, directory, batch=BATCH, parser_version=1):
    assert re.fullmatch(r"product-ingredient-sources-\d{8}(?:-r\d+)?", batch)
    assert parser_version in (1, 2)
    changes, pending, outcomes = [], [], Counter()
    for item in inventory:
        product = item["p"]
        code = identity(product)
        source = directory / ((code or "missing") + ".json")
        if code is None or not source.is_file():
            reason = (
                "missing_exact_source_url"
                if code is None
                else (
                    "not_fetched_identity_unresolved"
                    if parser_version == 2
                    else "not_fetched_source_timeout"
                )
            )
            pending.append(
                {"sku": product["sku"], "name": product.get("name"), "reason": reason}
            )
            outcomes[reason] += 1
            continue
        evidence = json.loads(source.read_text())
        if evidence["status"] != "disclosure_found":
            pending.append(
                {
                    "sku": product["sku"],
                    "name": product.get("name"),
                    "reason": evidence["status"],
                }
            )
            outcomes[evidence["status"]] += 1
            continue
        assert evidence["sku"] == product["sku"] and evidence["source_sku"] == code
        assert evidence["source_url"] == product["source_url"]
        raw = evidence["ingredient_text"]
        assert hashlib.sha256(raw.encode()).hexdigest() == evidence["source_sha256"]
        tokens, variants, reason = (
            parse_v2(raw)
            if parser_version == 2
            else (parse_single_formula(raw), [], None)
        )
        patch = {
            "ingredients_disclosure_text": raw,
            "ingredients_disclosure_source_url": evidence["source_url"],
            "ingredients_disclosure_source_endpoint": evidence["source_endpoint"],
            "ingredients_disclosure_source_field": evidence["source_field"],
            "ingredients_disclosure_source_sku": code,
            "ingredients_disclosure_sha256": evidence["source_sha256"],
            "ingredients_disclosure_checked_at": evidence["checked_at"],
            "ingredients_disclosure_volume": evidence.get("volume_text") or "",
            "ingredients_disclosure_batch": batch,
            "ingredients_disclosure_parse_status": "single_formula"
            if tokens
            else "variant_formulas"
            if variants
            else "needs_variant_review",
        }
        if tokens:
            patch.update(
                ingredients_inci=tokens,
                ingredients_source_url=evidence["source_url"],
                ingredients_checked_at=evidence["checked_at"],
                ingredients_evidence_level="retailer_full_ingredient_disclosure",
                ingredients_source_sha256=evidence["source_sha256"],
                ingredients_reviewed_by="source-check-" + batch,
            )
        if parser_version == 2:
            patch["ingredients_disclosure_variants_json"] = json.dumps(
                variants, ensure_ascii=False, sort_keys=True
            )
            patch["ingredients_disclosure_review_reason"] = reason or ""
        if "_original_source_url" in product:
            assert not product["_original_source_url"] and product.get(
                "_source_identity_evidence"
            )
            patch["source_url"] = product["source_url"]
        if variants:
            pending.append(
                {
                    "sku": product["sku"],
                    "name": product.get("name"),
                    "reason": "variant_formulas_separate_from_single_formula",
                }
            )
        elif not tokens:
            pending.append(
                {
                    "sku": product["sku"],
                    "name": product.get("name"),
                    "reason": "needs_variant_review",
                }
            )
        outcomes[patch["ingredients_disclosure_parse_status"]] += 1
        change = {
            "sku": product["sku"],
            "name": product.get("name"),
            "expected_source_url": product.get(
                "_original_source_url", product["source_url"]
            ),
            "patch": patch,
            "exact_target_terms": sorted(
                {t.casefold() for t in (tokens or [])} & TARGETS.keys()
            ),
        }
        if product.get("_source_identity_evidence"):
            change["source_identity"] = product["_source_identity_evidence"]
        changes.append(change)
    return {
        "batch_id": batch,
        "parser_version": parser_version,
        "inventory_count": len(inventory),
        "source": "OLIVE YOUNG exact-SKU public Ingredients disclosure",
        "policy": "No inferred formula, no derivative renaming, no frontend changes; ambiguous panels retain original formula fields.",
        "outcomes": dict(outcomes),
        "changes": changes,
        "pending": pending,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--batch", default=BATCH)
    parser.add_argument("--parser-version", type=int, default=1, choices=(1, 2))
    args = parser.parse_args()
    result = prepare(
        json.loads(args.inventory.read_text()),
        args.sources,
        args.batch,
        args.parser_version,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                "sha256": fingerprint(result),
                "changes": len(result["changes"]),
                "outcomes": result["outcomes"],
            },
            ensure_ascii=False,
        )
    )
