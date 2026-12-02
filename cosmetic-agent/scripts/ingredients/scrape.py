"""Explicit maintenance CLI. Importing this module never sends a request.

One request, 30-second timeout, no automatic retry. Requires FIRECRAWL_API_KEY.
Generated content still requires human review before entering the knowledge graph.
"""

import argparse
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ENDPOINT = "https://api.firecrawl.dev/v1/scrape"
SCHEMA = {
    "type": "object",
    "properties": {
        "成分英文名": {"type": "string"},
        "INCI 名稱": {
            "type": "string",
            "description": "Extract from 'Chemical/IUPAC Name'",
        },
        "正規化名稱": {"type": "string", "description": "CAS number"},
        "別名": {"type": "string", "description": "Also-called-like-this"},
        "成分類型": {
            "type": "array",
            "items": {"type": "string"},
            "description": "e.g., exfoliant, buffering. Tag as '酸類' if applicable.",
        },
        "常見功效": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Combine 'What-it-does' and 'Quick Facts'.",
        },
        "適合哪些膚質或問題": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Extract specific skin concerns like 'Acne', 'Blackheads', 'Whiteheads', 'Oily skin'. Avoid vague terms like 'Problem skin' if more specific ones are available.",
        },
        "不適合哪些膚質或情境": {
            "type": "string",
            "description": "Identify types that should AVOID this based on context (e.g., sensitive/rosacea).",
        },
        "常見風險": {
            "type": "string",
            "description": "Mention potential side effects like stinging, redness, or dryness. Also note if aspirin-allergic individuals should be cautious due to chemical similarity.",
        },
        "使用注意事項": {
            "type": "string",
            "description": "Concentration and pH requirements.",
        },
        "禁忌": {"type": "string"},
    },
    "required": ["成分英文名", "適合哪些膚質或問題", "不適合哪些膚質或情境"],
}
PROMPT = "You are a professional cosmetic chemist. Analyze the ingredient text with high logical precision: 1. DISTINGUISH SUITABILITY: If a skin type is advised to use alternatives (e.g., 'If rosacea, choose BHA instead'), strictly categorize it as UNSUITABLE. 2. SAFETY FIRST: Extract all warnings, including stinging sensations and allergen alerts (like aspirin similarity). 3. CLEAN OUTPUT: Remove technical artifacts like [more], [less], backslashes, or URLs from the text. 4. SPECIFICITY: Prefer specific skin conditions (e.g., 'Blackheads') over general terms (e.g., 'Problem skin')."


def scrape(url: str, api_key: str) -> dict:
    payload = {
        "url": url,
        "formats": ["markdown", "extract"],
        "extract": {"schema": SCHEMA, "prompt": PROMPT},
    }
    request = Request(
        ENDPOINT,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        body = json.load(response)
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict):
        raise ValueError("Scraper returned no data object")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument(
        "--output-dir", type=Path, default=Path(__file__).resolve().parents[3] / "data"
    )
    args = parser.parse_args(argv)
    if urlparse(args.url).scheme not in {"http", "https"}:
        parser.error("Expected an http(s) ingredient source URL")
    key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if not key:
        parser.error("Set FIRECRAWL_API_KEY in the environment")
    try:
        data = scrape(args.url, key)
    except HTTPError as error:
        parser.exit(1, f"Scrape failed with HTTP {error.code}; no retry sent.\n")
    except (URLError, TimeoutError, ValueError):
        parser.exit(1, "Scrape failed or timed out; no retry sent.\n")
    slug = (
        re.sub(
            r"[^a-zA-Z0-9_-]+", "_", urlparse(args.url).path.rstrip("/").split("/")[-1]
        )
        or "ingredient"
    )
    markdown = data.get("markdown")
    extracted = data.get("extract")
    if isinstance(markdown, str):
        folder = args.output_dir / "raw_markdown"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (slug + ".md")).write_text(markdown, encoding="utf-8")
    if isinstance(extracted, dict):
        folder = args.output_dir / "processed_json"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (slug + "_master.json")).write_text(
            json.dumps(extracted, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print("Saved source material; review is required before publication.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
