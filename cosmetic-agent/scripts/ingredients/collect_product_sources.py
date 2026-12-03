"""Collect exact-SKU public retailer ingredient disclosures; never writes a DB.

Input is a projected Product inventory, not credentials. One sequential request
per known SKU, no retries. Stop on rate limiting, access denial or transport
failure. Cache each response for resumable review without re-requesting it.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import time
from urllib.parse import parse_qs, urlsplit

import requests

ENDPOINT = "https://global.oliveyoung.com/product/description-info"


def identity(product):
    sku = product.get("sku") or ""
    if not re.fullmatch(r"OLIVEYOUNG-G[AS][0-9]+", sku):
        return None
    url = urlsplit(product.get("source_url") or "")
    code = sku.removeprefix("OLIVEYOUNG-")
    if (
        url.scheme != "https"
        or url.netloc != "global.oliveyoung.com"
        or url.path != "/product/detail"
        or parse_qs(url.query).get("prdtNo") != [code]
    ):
        return None
    return code


def disclosure(body, code):
    rows = body.get("description") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        return {"status": "missing_disclosure"}
    ingredients = [r for r in rows if r.get("prdtNotcItemCode") == "045"]
    if len(ingredients) != 1 or ingredients[0].get("prdtNo") != code:
        return {"status": "missing_or_ambiguous_ingredients"}
    row = ingredients[0]
    if str(row.get("codeDtlName", "")).strip().lower() != "ingredients":
        return {"status": "unexpected_field_label"}
    raw = row.get("itemCont")
    if not isinstance(raw, str) or not raw.strip():
        return {"status": "empty_ingredients"}
    volume = [
        r.get("itemCont")
        for r in rows
        if r.get("prdtNo") == code and r.get("prdtNotcItemCode") == "040"
    ]
    return {
        "status": "disclosure_found",
        "ingredient_text": raw,
        "volume_text": volume[0] if len(volume) == 1 else None,
        "source_field": "description[prdtNotcItemCode=045].itemCont",
        "source_field_label": row["codeDtlName"],
        "source_sku": code,
        "source_sha256": hashlib.sha256(raw.encode()).hexdigest(),
    }


def parse_single_formula(raw, *, max_tokens=180):
    """Conservative tokenization; ambiguous options/sets stay review-only."""
    text = html.unescape(raw).replace("\\r\\n", "\n").replace("\\n", "\n")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]*>", "", text).strip()
    if (
        not text
        or len(text) > 18000
        or re.search(r"[\[\]{}*★■▶●]", text)
        or re.search(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text)
        or re.search(
            r"refer to|see (?:the )?pack|ingredients? (?:may|are subject to)|option\s*\d|^\s*\d+\.",
            text,
            re.I,
        )
    ):
        return None
    # Product-name headers, multiple ingredient panels and slash-delimited
    # paragraphs need review; a single Aqua/Water name remains a single token.
    if re.search(r"(?:^|\n)\s*[^,\n]{3,100}:|\n\s*\n", text):
        return None
    tokens, start, depth = [], 0, 0
    for n, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return None
        if char in ",;" and depth == 0:
            # Preserve chemical numeric locants such as 1,2-Hexanediol.
            if (
                char == ","
                and n
                and text[n - 1].isdigit()
                and n + 1 < len(text)
                and text[n + 1].isdigit()
            ):
                continue
            tokens.append(text[start:n].strip())
            start = n + 1
    tokens.append(text[start:].strip().rstrip("."))
    if any("\n" in t or ":" in t for t in tokens):
        return None
    tokens = [re.sub(r"\s+", " ", t).strip() for t in tokens]
    if (
        depth
        or not 3 <= len(tokens) <= max_tokens
        or any(not t or len(t) > 150 for t in tokens)
    ):
        return None
    if any(
        re.search(
            r"please|ingredient list|manufactur|expiration|how to use|warning|cream\s+\d|serum\s+\d",
            t,
            re.I,
        )
        for t in tokens
    ):
        return None
    if len({t.casefold() for t in tokens}) != len(tokens):
        return None
    return tokens


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--limit", type=int, default=1600)
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    records = json.loads(args.inventory.read_text())
    session = requests.Session()
    session.headers.update(
        {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"}
    )
    count = 0
    for item in records:
        p = item["p"]
        code = identity(p)
        if code is None:
            continue
        target = args.output / (code + ".json")
        if target.exists():
            continue
        if count >= args.limit:
            break
        session.headers["Referer"] = p["source_url"]
        try:
            response = session.post(
                ENDPOINT, json={"prdtNo": code}, timeout=(8, 20), allow_redirects=False
            )
        except requests.RequestException as exc:
            print(
                json.dumps({"stopped": type(exc).__name__, "sku": p["sku"]}), flush=True
            )
            return 2
        if response.status_code != 200 or len(response.content) > 2_000_000:
            print(
                json.dumps(
                    {
                        "stopped": "unexpected_response",
                        "http": response.status_code,
                        "sku": p["sku"],
                    }
                ),
                flush=True,
            )
            return 2
        try:
            result = disclosure(response.json(), code)
        except ValueError:
            print(
                json.dumps({"stopped": "non_json_response", "sku": p["sku"]}),
                flush=True,
            )
            return 2
        result.update(
            sku=p["sku"],
            catalog_name=p.get("name"),
            source_url=p["source_url"],
            checked_at=datetime.now(timezone.utc).isoformat(),
            source_endpoint=ENDPOINT,
        )
        if result["status"] == "disclosure_found":
            result["parsed_inci"] = parse_single_formula(result["ingredient_text"])
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        target.chmod(0o600)
        count += 1
        if count % 25 == 0:
            print(
                json.dumps(
                    {
                        "fetched_this_run": count,
                        "cached": len(list(args.output.glob("*.json"))),
                    }
                ),
                flush=True,
            )
        time.sleep(0.15)
    print(
        json.dumps(
            {"fetched_this_run": count, "cached": len(list(args.output.glob("*.json")))}
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
