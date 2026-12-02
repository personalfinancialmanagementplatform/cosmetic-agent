"""Shared, offline source catalog for graph normalization and demo generation.

Only observed ID/URL bindings and explicitly scoped review artifacts are used.
This module reads files only when called; it imports no application or model.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "data/knowledge_patches/closed_comedones_v1.json"
SOURCE_LINKS = ROOT / "data/knowledge_audits/reviewed_source_links_2026-12-01.json"
LICENSE_REVIEW = ROOT / "data/knowledge_audits/tfda_license_source_review_2026-12-01.json"
SOURCE_RESOLUTION_REVIEW = ROOT / "data/knowledge_audits/source_resolution_review_2026-12-01.json"


def public_url(value):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return None
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password else None
    except ValueError:
        return None


def source_catalog(snapshot, patch):
    """Preserve only observed ID/URL bindings; never guess a missing source."""
    catalog = {}

    def add(identifier, url, title, origin):
        url = public_url(url)
        if not isinstance(identifier, str) or not identifier or not url:
            return
        source = catalog.setdefault(identifier, {"id": identifier, "references": []})
        ref = {"url": url, "title": title if isinstance(title, str) else "", "observed_in": origin}
        if ref not in source["references"]:
            source["references"].append(ref)

    for source in patch.get("sources", []):
        add(source.get("id"), source.get("url"), source.get("title"), "closed_comedones_v1.json")
    for record in snapshot["nodes"] + snapshot["edges"]:
        for fields in (record, record.get("properties") or {}):
            ids, urls, titles = fields.get("source_ids"), fields.get("evidence_urls"), fields.get("evidence_titles", [])
            if not isinstance(ids, list) or not isinstance(urls, list) or len(ids) != len(urls):
                continue
            for index, (identifier, url) in enumerate(zip(ids, urls)):
                title = titles[index] if isinstance(titles, list) and index < len(titles) else ""
                add(identifier, url, title, record["id"])
    return dict(sorted(catalog.items()))


def reconciled_source_catalog(snapshot, snapshot_hash):
    """Shared observed source bindings; not an approval of individual claims."""
    catalog = source_catalog(snapshot, json.loads(PATCH.read_text()))
    links = json.loads(SOURCE_LINKS.read_text())
    if links["baseline_sha256"] != snapshot_hash:
        raise ValueError("source link review belongs to a different snapshot")
    regulatory = json.loads(LICENSE_REVIEW.read_text())
    if (regulatory["baseline"]["sha256"] != snapshot_hash
            or regulatory.get("dataset_identity_restored") is not True
            or regulatory.get("individual_records_verified") is not False):
        raise ValueError("regulatory catalog link requires its scoped baseline review")
    catalog_source = {
        "id": regulatory["dataset_identity"]["source_id"],
        "url": regulatory["source_id_reconstruction"]["proposed_entry_url"],
        "title": regulatory["source_id_reconstruction"]["proposed_entry_title"],
        "method": "automated-source-check", "review_path": LICENSE_REVIEW.name,
        "verification_scope": "dataset-identity-only-individual-records-unverified",
    }
    resolution = json.loads(SOURCE_RESOLUTION_REVIEW.read_text())
    if (resolution.get("baseline_sha256") != snapshot_hash
            or resolution.get("source_identity_restored") is not True
            or resolution.get("clinical_approval_granted") is not False):
        raise ValueError("source resolution requires its scoped baseline review")
    for source in [*links["sources"], catalog_source, *resolution["sources"]]:
        url = public_url(source["url"])
        if not url or source.get("method") != "automated-source-check":
            raise ValueError("source link has not passed the expected URL review")
        catalog.setdefault(source["id"], {"id": source["id"], "references": []})["references"].append({
            "url": url, "title": source["title"],
            "observed_in": source.get("review_path", "reviewed_source_links_2026-12-01.json"),
            **({"verification_scope": source["verification_scope"]} if "verification_scope" in source else {}),
        })
    return catalog, regulatory
