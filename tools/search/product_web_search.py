"""Small, source-preserving web fallback for named cosmetic products.

This tool is intentionally not part of normal catalogue ranking.  It runs only
for a named product/brand detail request, or after an explicit brand constraint
returns no local catalogue rows.
"""

from __future__ import annotations

import json
import ipaddress
import os
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from openai import OpenAI
import requests
from bs4 import BeautifulSoup


DETAIL_MARKERS = (
    "好用嗎", "評價", "心得", "成分", "功效", "作用", "怎麼用",
    "適合嗎", "安全嗎", "會刺激嗎", "會過敏嗎", "多少錢", "價格",
    "哪裡買", "通路", "新款",
)


def should_search_named_product(intent) -> bool:
    """Return True only for a product detail lookup, never a generic question."""
    query = str(getattr(intent, "raw_query", "") or "").strip()
    brands = [
        str(value).strip()
        for value in (getattr(intent, "brand_preference", None) or [])
        if str(value).strip()
    ]
    if brands:
        return True
    if not any(marker in query for marker in DETAIL_MARKERS):
        return False
    product_hints = (
        "這款", "這瓶", "這罐", "商品", "產品", "品牌", "牌子",
        "精華", "乳液", "乳霜", "化妝水", "洗面", "防曬", "面膜",
        "潔顏", "眼霜", "凝膠",
    )
    return any(hint in query for hint in product_hints)


def _extract_json(text: str) -> dict[str, Any]:
    start = text.find("{")
    end = text.rfind("}") + 1
    if start < 0 or end <= start:
        raise ValueError("web search response did not contain JSON")
    return json.loads(text[start:end])


def _extract_sources(value: Any, limit: int = 5) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []
    seen: set[str] = set()

    def walk(item: Any) -> None:
        if len(sources) >= limit:
            return
        if isinstance(item, dict):
            url = item.get("url")
            if isinstance(url, str) and url.startswith(("https://", "http://")):
                normalized = url.strip()
                if normalized not in seen:
                    seen.add(normalized)
                    sources.append({
                        "title": str(item.get("title") or "網頁來源").strip(),
                        "url": normalized,
                    })
            for child in item.values():
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)

    walk(value)
    return sources


def _stable_web_id(name: str) -> str:
    normalized = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "-", name.casefold()).strip("-")
    return f"web:{normalized[:80]}"


def _is_safe_public_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    hostname = parsed.hostname.casefold()
    if hostname == "localhost" or hostname.endswith(".local") or "." not in hostname:
        return False
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return True
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
    )


def _clean_product_title(title: str, brand_hint: str = "") -> str:
    value = re.sub(r"\s+", " ", str(title or "")).strip()
    if "推薦：" in value:
        value = value.split("推薦：", 1)[1]
    if brand_hint:
        value = re.sub(
            rf"\s*[-｜|]\s*{re.escape(brand_hint)}\s*$",
            "",
            value,
            flags=re.I,
        )
    return value[:140].strip(" -｜|")


def _infer_category(name: str, fallback: str | None = None) -> str:
    mapping = (
        ("化妝水", ("化妝水", "爽膚水", "機能水")),
        ("洗面乳", ("洗面", "潔面", "潔顏", "洗顏")),
        ("精華液", ("精華", "安瓶")),
        ("面膜", ("面膜", "泥膜", "凍膜")),
        ("防曬乳", ("防曬",)),
        ("乳液", ("乳液", "乳霜", "面霜", "凝乳")),
    )
    for category, keywords in mapping:
        if any(keyword in name for keyword in keywords):
            return category
    return fallback or "其他"


_WEB_CATEGORY_KEYWORDS = {
    "洗面乳": ("洗面", "潔面", "潔顏", "洗顏", "洗卸"),
    "化妝水": ("化妝水", "化粧水", "爽膚水", "機能水", "精華水"),
    "精華液": ("精華", "安瓶"),
    "面膜": ("面膜", "凍膜", "泥膜"),
    "防曬乳": ("防曬", "隔離"),
    "乳液": ("乳液", "乳霜", "面霜", "凝乳", "凝霜", "保濕乳", "修護乳", "修護霜"),
    "乳霜": ("乳霜", "面霜", "乳液", "凝霜", "凝乳", "保濕霜", "修護霜"),
    "保濕棉片": ("棉片",),
}


def _matches_requested_category(item, category) -> bool:
    """品類是使用者的硬性條件：web 結果不符品類一律不得輸出。"""
    if not category or str(category).strip() in {"", "不明", "未指定"}:
        return True
    keywords = _WEB_CATEGORY_KEYWORDS.get(str(category).strip())
    if not keywords:
        return True
    name = str((item or {}).get("name") or "")
    stated = str((item or {}).get("category") or "")
    if any(keyword in name for keyword in keywords):
        return True
    if any(keyword in stated for keyword in keywords):
        return True
    return str(category).strip() in stated


def _product_from_source_pages(
    sources: list[dict[str, str]],
    *,
    brand_hint: str = "",
    category: str | None = None,
    search_terms: list[str] | None = None,
    excluded_urls: set[str] | None = None,
) -> dict[str, Any] | None:
    """Read public page metadata only; never execute or follow page instructions."""
    ranked_sources = sorted(
        sources,
        key=lambda item: (
            0 if "/product/content" in item.get("url", "").casefold()
            else 1 if "/product/" in item.get("url", "").casefold()
            else 2
        ),
    )
    for source in ranked_sources[:5]:
        url = str(source.get("url") or "").strip()
        detail_name_hint = ""
        if url in (excluded_urls or set()) or not _is_safe_public_url(url):
            continue
        try:
            response = requests.get(
                url,
                timeout=12,
                allow_redirects=False,
                headers={"User-Agent": "Mozilla/5.0 (compatible; ProductLookup/1.0)"},
            )
            if response.status_code != 200 or len(response.content) > 2_000_000:
                continue
            soup = BeautifulSoup(response.text, "html.parser")
            # Search results sometimes expose a category/list page instead of
            # a product page.  Follow exactly one same-site product detail link,
            # preferring anchor text that matches the requested concern/category.
            if "/product/content" not in url.casefold():
                terms = [
                    str(term).strip().casefold()
                    for term in (search_terms or []) + ([category] if category else [])
                    if str(term).strip()
                ]
                if "舒敏" in terms:
                    terms.extend(["舒緩", "敏感"])
                detail_candidates = []
                for anchor in soup.find_all("a", href=True):
                    href = str(anchor.get("href") or "")
                    if "/product/content" not in href.casefold():
                        continue
                    text = anchor.get_text(" ", strip=True)
                    if not text:
                        continue
                    detail_url = urljoin(url, href)
                    if urlparse(detail_url).hostname != urlparse(url).hostname:
                        continue
                    normalized_text = text.casefold()
                    score = sum(term in normalized_text for term in terms)
                    if not category and any(
                        term in normalized_text
                        for term in ("卸妝", "洗面", "潔膚", "潔顏")
                    ):
                        score -= 1
                    detail_candidates.append((score, text, detail_url))
                if detail_candidates:
                    detail_candidates.sort(key=lambda item: (-item[0], item[1]))
                    detail_name_hint = detail_candidates[0][1]
                    detail_url = detail_candidates[0][2]
                    detail_response = requests.get(
                        detail_url,
                        timeout=12,
                        allow_redirects=False,
                        headers={
                            "User-Agent": "Mozilla/5.0 (compatible; ProductLookup/1.0)"
                        },
                    )
                    if (
                        detail_response.status_code == 200
                        and len(detail_response.content) <= 2_000_000
                    ):
                        url = detail_url
                        response = detail_response
                        soup = BeautifulSoup(response.text, "html.parser")
            title_tag = soup.find("meta", attrs={"property": "og:title"})
            raw_title = (
                title_tag.get("content")
                if title_tag and title_tag.get("content")
                else soup.title.get_text(" ", strip=True) if soup.title else ""
            )
            raw_title = raw_title or detail_name_hint
            name = _clean_product_title(raw_title, brand_hint=brand_hint)
            if not name:
                continue
            description_tag = (
                soup.find("meta", attrs={"property": "og:description"})
                or soup.find("meta", attrs={"name": "description"})
            )
            page_description = str(
                description_tag.get("content")
                if description_tag and description_tag.get("content")
                else ""
            ).strip()
            page_description = re.sub(r"\s+", " ", page_description)
            source["title"] = raw_title[:120] or source.get("title") or "官方商品頁"
            source["url"] = url
            sources.remove(source)
            sources.insert(0, source)
            return {
                "name": name,
                "brand": brand_hint or "未標示",
                "category": _infer_category(name, category),
                "price": None,
                "currency": "TWD",
                "summary": page_description[:180] or f"官方頁面列有「{name}」，可查看完整商品資訊。",
                "source_url": url,
            }
        except (requests.RequestException, ValueError) as error:
            print(f"[ProductWebSearch] source metadata failed for {url}: {error}")
            continue
    return None


def _fallback_product_from_text(
    text: str,
    *,
    brand_hint: str = "",
    category: str | None = None,
) -> dict[str, Any] | None:
    """Recover one cited result when the search model returns prose, not JSON."""
    normalized = str(text or "").strip()
    if not normalized:
        return None
    bold_match = re.search(r"\*\*([^*]{2,120})\*\*", normalized)
    label_match = re.search(
        r"(?:商品名稱|產品名稱)\s*[：:]\s*([^\n]{2,120})",
        normalized,
    )
    name = (
        bold_match.group(1)
        if bold_match
        else label_match.group(1) if label_match else ""
    ).strip(" *。")
    if not name:
        return None
    summary = re.sub(r"\s+", " ", normalized)
    return {
        "name": name,
        "brand": brand_hint or "未標示",
        "category": category or "其他",
        "price": None,
        "summary": summary[:180],
    }


def search_named_product(
    query: str,
    *,
    skin_type: str = "unknown",
    concerns: list[str] | None = None,
    category: str | None = None,
    brand_hint: str = "",
    max_results: int = 3,
    client: OpenAI | None = None,
) -> dict:
    """Search the live web and return up to three concise, cited candidates."""
    max_results = max(1, min(int(max_results or 3), 3))
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if client is None and not api_key:
        return {
            "products": [],
            "warnings": [],
            "source": "web",
            "status": "unavailable",
            "message": "目前無法使用網路商品搜尋。",
        }

    client = client or OpenAI(
        api_key=api_key,
        timeout=float(os.getenv("PRODUCT_WEB_SEARCH_TIMEOUT_SECONDS", "45")),
        max_retries=1,
    )
    model = os.getenv("PRODUCT_WEB_SEARCH_MODEL", "gpt-5.5").strip() or "gpt-5.5"
    concern_text = "、".join(concerns or []) or "未指定"
    category_text = category if category and category != "不明" else "未指定"
    if category_text != "未指定" and category_text not in query:
        query = f"{query} {category_text}"
    category_rule = (
        "品類是硬性條件：每一筆都必須是此品類的商品，其他品類一律不得列入。"
        if category_text != "未指定"
        else ""
    )
    prompt = (
        f"搜尋台灣官方品牌頁：{query}。"
        f"膚質 {skin_type}；需求 {concern_text}；品類 {category_text}。{category_rule}"
        f"選出 {max_results} 個最相關且彼此不同的真實商品。"
        "每一筆必須是不同商品的官方商品詳情頁；禁止使用品牌首頁、分類頁或重複商品。"
        "只可使用官方品牌頁或官方商城頁的資訊，不採用論壇、內容農場或搜尋摘要。"
        "依每個來源頁的商品資訊，生成一段 45 到 80 字的繁體中文簡短介紹，"
        "並自然說明它與使用者需求的關聯；不要使用 emoji、直線分隔符或制式 AI 開場。"
        "不得猜測未明載的價格、成分或功效。"
        "不得使用治療、醫治、消炎、殺菌、抗菌、醫師推薦或消除痘痘等宣稱。"
        "只輸出 JSON 物件，格式為："
        '{"products":[{"name":"商品名稱","brand":"品牌","category":"品類",'
        '"price":null,"currency":"TWD","summary":"來源導向的簡短介紹",'
        '"source_url":"該商品唯一的官方網址"}]}。'
    )

    try:
        response = client.responses.create(
            model=model,
            tools=[{
                "type": "web_search",
                "search_context_size": "medium",
            }],
            tool_choice="auto",
            include=["web_search_call.action.sources"],
            input=prompt,
            max_output_tokens=1200,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "external_product_recommendations",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "products": {
                                "type": "array",
                                "minItems": max_results,
                                "maxItems": max_results,
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "brand": {"type": "string"},
                                        "category": {"type": "string"},
                                        "price": {"type": ["number", "null"]},
                                        "currency": {"type": "string"},
                                        "summary": {"type": "string"},
                                        "source_url": {"type": "string"},
                                    },
                                    "required": [
                                        "name", "brand", "category", "price",
                                        "currency", "summary", "source_url",
                                    ],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["products"],
                        "additionalProperties": False,
                    },
                },
            },
            store=False,
        )
        try:
            parsed = _extract_json(response.output_text or "")
        except (ValueError, json.JSONDecodeError):
            fallback = _fallback_product_from_text(
                response.output_text or "",
                brand_hint=brand_hint,
                category=category,
            )
            parsed = {"products": [fallback] if fallback else []}
        response_data = (
            response.model_dump()
            if hasattr(response, "model_dump")
            else {}
        )
        sources = _extract_sources(response_data)
        print(
            "[ProductWebSearch] "
            f"text_chars={len(response.output_text or '')}, sources={len(sources)}"
        )
        existing = [
            item for item in (parsed.get("products") or [])
            if isinstance(item, dict)
            and _matches_requested_category(item, category)
        ]
        if not existing and sources:
            source_product = _product_from_source_pages(
                sources,
                brand_hint=brand_hint,
                category=category,
                search_terms=concerns,
            )
            if source_product and _matches_requested_category(
                source_product, category
            ):
                existing.append(source_product)

        # Some web-search models return one cited result even when asked for a
        # JSON list.  Run bounded follow-up searches instead of turning brand
        # homepages or duplicate URLs into extra recommendations.
        for _attempt in range(max_results * 2):
            if len(existing) >= max_results:
                break
            excluded_names = [
                str(item.get("name") or "").strip()
                for item in existing
                if str(item.get("name") or "").strip()
            ]
            followup_prompt = (
                f"{prompt}\n這次只找一個新的官方商品詳情頁。"
                f"不要重複以下商品：{'、'.join(excluded_names) or '無'}。"
                "不要回傳品牌首頁或分類頁。"
            )
            followup_response = client.responses.create(
                model=model,
                tools=[{
                    "type": "web_search",
                    "search_context_size": "medium",
                }],
                tool_choice="auto",
                include=["web_search_call.action.sources"],
                input=followup_prompt,
                max_output_tokens=500,
                store=False,
            )
            followup_data = (
                followup_response.model_dump()
                if hasattr(followup_response, "model_dump")
                else {}
            )
            followup_sources = _extract_sources(followup_data)
            source_product = _product_from_source_pages(
                followup_sources,
                brand_hint=brand_hint,
                category=category,
                search_terms=concerns,
            )
            if not source_product:
                continue
            if not _matches_requested_category(source_product, category):
                continue
            candidate_name = re.sub(
                r"\W+", "", str(source_product.get("name") or "").casefold()
            )
            candidate_slug = urlparse(
                str(source_product.get("source_url") or "")
            ).path.rstrip("/").rsplit("/", 1)[-1].casefold()
            existing_names = {
                re.sub(r"\W+", "", str(item.get("name") or "").casefold())
                for item in existing
            }
            existing_slugs = {
                urlparse(str(item.get("source_url") or ""))
                .path.rstrip("/").rsplit("/", 1)[-1].casefold()
                for item in existing
            }
            if candidate_name in existing_names or candidate_slug in existing_slugs:
                continue
            existing.append(source_product)
            for source in followup_sources:
                if source not in sources:
                    sources.append(source)
        parsed = {"products": existing}
        products = []
        seen_names: set[str] = set()
        seen_urls: set[str] = set()
        seen_product_slugs: set[str] = set()
        source_by_url = {
            str(source.get("url") or "").strip(): source
            for source in sources
            if isinstance(source, dict)
        }
        unused_sources = [source for source in sources if isinstance(source, dict)]
        for item in (parsed.get("products") or [])[:max_results]:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            summary = str(item.get("summary") or "").strip()
            if not name or not summary or not sources:
                continue
            if not _matches_requested_category(item, category):
                continue
            normalized_name = re.sub(r"\W+", "", name.casefold())
            summary = re.sub(r"[|｜]+", "，", summary)
            summary = re.sub(
                "[\U0001F300-\U0001FAFF\U00002600-\U000027BF]",
                "",
                summary,
            )
            summary = re.sub(r"\s+", " ", summary).strip(" ，")
            requested_url = str(item.get("source_url") or "").strip()
            selected_source = source_by_url.get(requested_url)
            if not requested_url and unused_sources:
                selected_source = unused_sources[0]
            if selected_source is None:
                continue
            selected_url = str(selected_source.get("url") or "").strip()
            selected_path = urlparse(selected_url).path.strip("/")
            if not selected_path:
                continue
            product_slug = selected_path.rsplit("/", 1)[-1].casefold()
            if (
                normalized_name in seen_names
                or selected_url in seen_urls
                or product_slug in seen_product_slugs
            ):
                continue
            if selected_source in unused_sources:
                unused_sources.remove(selected_source)
            seen_names.add(normalized_name)
            seen_urls.add(selected_url)
            seen_product_slugs.add(product_slug)
            price = item.get("price")
            if not isinstance(price, (int, float)):
                price = None
            currency = str(item.get("currency") or "TWD").strip().upper()
            if price is not None and currency == "USD":
                price = int(round(price * float(os.getenv("PRODUCT_USD_TWD_RATE", "31.855"))))
            elif price is not None and currency != "TWD":
                price = None
            products.append({
                "id": _stable_web_id(name),
                "name": name,
                "brand": str(item.get("brand") or "未標示").strip(),
                "category": str(item.get("category") or "其他").strip(),
                "price": price,
                "currency": "TWD",
                "copy": summary[:90].rstrip("，、；： ") + ("" if summary[:90].endswith(("。", "！", "？")) else "。"),
                "recommendation_reason": "本地商品庫沒有符合項目，改查最新網頁資料",
                "is_partner": False,
                "is_web_result": True,
                "reference_url": selected_url,
                "sources": [selected_source],
            })
        return {
            "products": products,
            "warnings": [],
            "graph_summary": "",
            "total_candidates": len(products),
            "source": "web",
            "status": "success" if products else "not_found",
            "message": "" if products else "網路上也找不到足夠可信的商品資料。",
        }
    except Exception as error:
        print(f"[ProductWebSearch] 搜尋失敗：{error}")
        return {
            "products": [],
            "warnings": [],
            "graph_summary": "",
            "total_candidates": 0,
            "source": "web",
            "status": "unavailable",
            "message": "目前無法取得可信的網路商品資料，請稍後再試。",
        }
