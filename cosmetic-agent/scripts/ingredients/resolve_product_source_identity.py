"""Bounded public identity lookup for missing URLs and set component IDs.

Read-only retailer calls, no credentials, no retries; no database writes.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

import requests
from collect_product_sources import ENDPOINT, disclosure


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inventory", type=Path)
    ap.add_argument("sources", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    inventory = json.loads(args.inventory.read_text())
    candidates = []
    for row in inventory:
        p = row["p"]
        code = p["sku"].removeprefix("OLIVEYOUNG-")
        if not re.fullmatch(r"G[AS]\d+", code):
            continue
        cached = args.sources / (code + ".json")
        e = json.loads(cached.read_text()) if cached.exists() else {}
        if (
            not p.get("source_url")
            or code.startswith("GS")
            or (e and e.get("status") != "disclosure_found")
        ):
            candidates.append((p, code, cached))
    if len(candidates) > 30:
        raise ValueError("identity_lookup_bound_exceeded")
    args.output.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(
        {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"}
    )
    calls = 0

    def fetch(endpoint, code):
        nonlocal calls
        calls += 1
        assert calls <= 60
        r = session.post(
            endpoint, json={"prdtNo": code}, timeout=(8, 20), allow_redirects=False
        )
        if r.status_code != 200 or len(r.content) > 2_000_000:
            raise ValueError("unexpected_http_" + str(r.status_code))
        time.sleep(0.2)
        return r.json()

    for p, code, cached in candidates:
        dest = args.output / (code + ".json")
        if dest.exists():
            continue
        url = "https://global.oliveyoung.com/product/detail?prdtNo=" + code
        session.headers["Referer"] = url
        try:
            data = fetch("https://global.oliveyoung.com/product/detail-data", code)
            product = data.get("product") if isinstance(data, dict) else None
            result = {
                "sku": p["sku"],
                "catalog_name": p.get("name"),
                "expected_source_url": p.get("source_url"),
                "source_url": url,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
            if isinstance(product, dict) and product.get("prdtNo") == code:
                result.update(
                    status="exact_sku_identity",
                    source_name=product.get("prdtNameEn") or product.get("prdtName"),
                    components=[
                        {
                            "sku": i.get("prdtNo"),
                            "name": i.get("prdtName"),
                            "kind": i.get("orgPrdtGbnCode"),
                        }
                        for i in (product.get("cmpntPrdtList") or [])
                    ],
                )
                if not cached.exists():
                    evidence = disclosure(fetch(ENDPOINT, code), code)
                    evidence.update(
                        sku=p["sku"],
                        catalog_name=p.get("name"),
                        source_url=url,
                        checked_at=result["checked_at"],
                        source_endpoint=ENDPOINT,
                    )
                    cached.write_text(
                        json.dumps(evidence, ensure_ascii=False, indent=2) + "\n"
                    )
                    cached.chmod(0o600)
            else:
                result["status"] = "source_product_not_available"
            dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
            dest.chmod(0o600)
            print(
                json.dumps(
                    {
                        "sku": p["sku"],
                        "status": result["status"],
                        "component_count": len(result.get("components", [])),
                    }
                ),
                flush=True,
            )
        except (requests.RequestException, ValueError) as exc:
            print(
                json.dumps(
                    {"stopped": type(exc).__name__, "sku": p["sku"], "calls": calls}
                ),
                flush=True,
            )
            return 2
    print(
        json.dumps({"identity_candidates": len(candidates), "calls": calls}), flush=True
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
