"""
藥妝保養品推薦 Agent — 內部 Orchestration 版本

內部決策流程：
1. 向量搜尋（Neo4j）
2. 商品分流：partner → graph_search / external → 既有成分資料清洗
3. A2A → 知識庫 Agent（有成分才查，查法規 allowed/banned claims）
4. 過濾禁忌成分
5. 排序（安全與預算 → 需求相關性 → partner 僅作同分條件）
6. copywriting_tool 生成合規文案
7. 回傳結構化推薦列表
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

import os
import re
import time
import warnings
import requests
warnings.filterwarnings("ignore")

from core.observability import observe_pipeline_stage
from FlagEmbedding import BGEM3FlagModel
from neo4j import GraphDatabase
from schemas.intent import IntentParseResult
from tools.search.graph_search import graph_search, format_graph_result
from tools.agent.copywriting_tool import generate_copy
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI", "").strip()
NEO4J_USER = os.getenv("NEO4J_USER", "").strip()
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "").strip()
TAIDE_URL      = os.getenv("TAIDE_BASE_URL", "http://localhost:8000/v1")
EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "http://127.0.0.1:8002/v1").rstrip("/")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "bge-m3")
EMBEDDING_TIMEOUT_SECONDS = max(0.1, float(os.getenv("EMBEDDING_TIMEOUT_SECONDS", "2.0")))

# The imported Olive Young catalogue uses USD, while the Taiwan catalogues use
# TWD.  Keep the conversion configurable, but use the latest Bank of Taiwan
# spot selling rate available when this change was made (2026-09-18).
_CATALOG_SOURCE_CURRENCIES = {
    "oliveyoung": "USD",
}
_TWD_EXCHANGE_RATES = {
    "TWD": 1.0,
    "USD": float(os.getenv("PRODUCT_USD_TWD_RATE", "31.855")),
}

CATEGORY_MAP = {
    "面膜":    ["面膜"],
    "精華液":  ["精華液"],
    "化妝水":  ["化妝水"],
    "乳液":    ["乳液", "乳霜"],
    "乳霜":    ["乳霜", "乳液"],
    "洗面乳":  ["洗面乳"],
    "防曬乳":  ["防曬乳"],
    "保濕棉片":["保濕棉片"],
    "不明":    None,
}

# Most imported catalogue rows use the broad category ``臉部保養``.  A strict
# category equality filter therefore made 8k+ valid products impossible to
# recommend.  These name hints are retrieval constraints (not claim evidence):
# they only decide whether a row can enter the semantic ranking pool.
_CATEGORY_NAME_KEYWORDS = {
    "洗面乳": ["洗面", "潔面", "洗顏", "潔顏", "潔淨露", "洗卸", "洗臉"],
    "面膜": ["面膜", "凍膜", "泥膜"],
    "精華液": ["精華", "安瓶"],
    "化妝水": ["化妝水", "爽膚水", "機能水", "化粧水"],
    "乳液": ["乳液", "乳霜", "凝乳", "保濕乳", "修護乳"],
    "乳霜": ["乳霜", "面霜", "乳液", "凝霜", "保濕霜", "修護霜"],
    "防曬乳": ["防曬", "隔離乳", "防曬乳"],
    "保濕棉片": ["棉片"],
}

_model  = None
_driver = None


# ──────────────────────────────────────────
# 基礎工具
# ──────────────────────────────────────────

def product_stable_key(product: dict) -> str:
    """Return one key for search candidates, rendered products, and seen state."""
    for field in ("id", "_id"):
        value = product.get(field)
        if value is not None and str(value).strip():
            return str(value).strip()
    normalized_name = " ".join(str(product.get("name") or "").split()).casefold()
    return f"name:{normalized_name}" if normalized_name else ""


def filter_unseen_products(products: list, excluded_product_ids=None) -> list:
    excluded_keys = {
        str(product_id).strip()
        for product_id in (excluded_product_ids or [])
        if str(product_id).strip()
    }
    return [
        product
        for product in products
        if product_stable_key(product) not in excluded_keys
    ]


def get_model():
    global _model
    if _model is None:
        _model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)
    return _model


def get_query_embedding(query: str) -> list:
    """Use the dedicated embedding server and fall back locally only once."""
    endpoint = f"{EMBEDDING_BASE_URL}/embeddings"
    try:
        response = requests.post(
            endpoint,
            json={"model": EMBEDDING_MODEL, "input": [query]},
            timeout=EMBEDDING_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json().get("data") or []
        vector = data[0].get("embedding") if data else None
        if not isinstance(vector, list) or len(vector) != 1024:
            raise ValueError("embeding service returned an invalid 1024-d vector")
        return vector
    except Exception as exc:
        _log("embedding_fallback", f"Dedicated embedding service unavailable: {exc}")
        model = get_model()
        return model.encode([query])["dense_vecs"][0].tolist()


def get_driver():
    global _driver
    if _driver is None:
        missing_neo4j = [
            name
            for name, value in (
                ("NEO4J_URI", NEO4J_URI),
                ("NEO4J_USER", NEO4J_USER),
                ("NEO4J_PASSWORD", NEO4J_PASSWORD),
            )
            if not value
        ]
        if missing_neo4j:
            raise RuntimeError(
                "缺少必要的 Neo4j 環境變數：" + ", ".join(missing_neo4j)
            )
        _driver = GraphDatabase.driver(
            NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)
        )
    return _driver


def _clean_ingredients(ing_list: list) -> list:
    """清洗 ingredients_list，過濾 concern ID 和過長描述"""
    if not ing_list:
        return []
    cleaned = []
    for item in ing_list:
        if not item:
            continue
        s = str(item).strip()
        if s.startswith('concern_'):
            continue
        if len(s) > 30:
            continue
        cleaned.append(s)
    return cleaned[:5]


def _parse_budget(budget) -> float:
    """從 budget_range 解析預算上限數字，解析失敗回傳 None"""
    if not budget:
        return None
    try:
        nums = re.findall(r'\d+\.?\d*', str(budget))
        if nums:
            return float(nums[-1])   # 取最後一個數字（「300元以內」→ 300）
    except (ValueError, TypeError):
        pass
    return None


def _normalize_catalog_price(product: dict) -> dict:
    """Return a catalogue row whose public price is always in New Taiwan dollars."""
    source = str(product.get("source") or "").strip().casefold()
    original_currency = _CATALOG_SOURCE_CURRENCIES.get(source, "TWD")
    original_price = product.get("price")
    try:
        numeric_price = float(original_price)
    except (TypeError, ValueError):
        product["price"] = None
        product["currency"] = "TWD"
        return product

    rate = _TWD_EXCHANGE_RATES.get(original_currency, 1.0)
    product["original_price"] = numeric_price
    product["original_currency"] = original_currency
    product["price"] = int(round(numeric_price * rate))
    product["currency"] = "TWD"
    return product


def _normalize_catalog_prices(products: list) -> list:
    return [_normalize_catalog_price(product) for product in products]


def _log(stage: str, msg: str):
    print(f"[ProductAgent/{stage}] {msg}")


_RANKING_WEIGHT_KEYS = (
    "safety_score",
    "price_value_score",
    "review_score",
    "ingredient_match_score",
    "brand_score",
)


def _safe_score(value, default: float = 0.5) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number > 1.0 and number <= 5.0:
        number = number / 5.0
    return max(0.0, min(number, 1.0))


def _normalize_personalization_context(value: dict = None) -> dict:
    """Accept only the small set of fields needed by deterministic ranking."""
    context = value if isinstance(value, dict) else {}
    customer_type = str(context.get("customer_type") or "").strip()
    supplied = context.get("ranking_weights")
    if not customer_type or not isinstance(supplied, dict):
        return {"enabled": False}

    weights = {}
    for key in _RANKING_WEIGHT_KEYS:
        try:
            weights[key] = max(float(supplied.get(key, 0)), 0.0)
        except (TypeError, ValueError):
            weights[key] = 0.0
    total = sum(weights.values())
    if total <= 0:
        return {"enabled": False}

    return {
        "enabled": True,
        "customer_type": customer_type,
        "customer_type_label": str(context.get("customer_type_label") or customer_type),
        "weights": {key: weights[key] / total for key in _RANKING_WEIGHT_KEYS},
        "preferred_brands": {
            str(item).strip().casefold()
            for item in (context.get("preferred_brands") or [])
            if str(item).strip()
        },
        "avoided_brands": {
            str(item).strip().casefold()
            for item in (context.get("avoided_brands") or [])
            if str(item).strip()
        },
    }


def _apply_personalization_scores(
    candidates: list,
    context: dict,
    warned_ids: set,
    explicit_brands: list = None,
) -> bool:
    """Add a secondary score without weakening safety/budget hard ordering."""
    normalized = _normalize_personalization_context(context)
    if not normalized.get("enabled") or not candidates:
        return False

    prices = []
    for product in candidates:
        try:
            price = float(product.get("price"))
            if price >= 0:
                prices.append(price)
        except (TypeError, ValueError):
            pass
    min_price = min(prices) if prices else None
    max_price = max(prices) if prices else None
    max_hits = max((int(p.get("concern_hits", 0) or 0) for p in candidates), default=0)

    preferred_brands = set(normalized["preferred_brands"])
    preferred_brands.update(
        str(item).strip().casefold()
        for item in (explicit_brands or [])
        if str(item).strip()
    )

    for product in candidates:
        try:
            price = float(product.get("price"))
        except (TypeError, ValueError):
            price = None
        if price is None or min_price is None or max_price is None:
            price_value = 0.5
        elif max_price == min_price:
            price_value = 0.5
        else:
            price_value = 1.0 - ((price - min_price) / (max_price - min_price))

        rating = product.get("review_score", product.get("rating"))
        review_score = _safe_score(rating, default=0.5)
        if max_hits > 0:
            ingredient_match = min(
                float(product.get("concern_hits", 0) or 0) / max_hits,
                1.0,
            )
        else:
            ingredient_match = _safe_score(product.get("score"), default=0.5)

        brand = str(product.get("brand") or "").strip().casefold()
        if brand and brand in normalized["avoided_brands"]:
            brand_score = 0.0
        elif preferred_brands:
            brand_score = 1.0 if brand in preferred_brands else 0.0
        else:
            brand_score = 0.5

        components = {
            "safety_score": 0.0 if product.get("id") in warned_ids else 1.0,
            "price_value_score": max(0.0, min(price_value, 1.0)),
            "review_score": review_score,
            "ingredient_match_score": ingredient_match,
            "brand_score": brand_score,
        }
        score = sum(
            normalized["weights"][key] * components[key]
            for key in _RANKING_WEIGHT_KEYS
        )
        product["personalization_score"] = round(score, 4)
        product["personalization_customer_type"] = normalized["customer_type"]

    return True


# ──────────────────────────────────────────
# Step 1：Neo4j 向量搜尋
# ──────────────────────────────────────────

def product_search(
    query: str,
    category: str = None,
    top_k: int = 120,
) -> list:
    """
    商品搜尋。

    有明確品類時：
    Product.category 命中，或泛用分類商品的名稱含品類線索即可進候選池，
    再於完整合格集合中計算向量相似度。

    沒有明確品類時：
    維持原本 product_vector_index 全庫向量搜尋。
    """
    embedding_started = time.perf_counter()
    vec = get_query_embedding(query)
    observe_pipeline_stage(
        "product",
        "embedding_encode",
        embedding_started,
    )

    target_cats = None
    if category and category != "不明":
        target_cats = CATEGORY_MAP.get(category, [category])
        if not target_cats:
            target_cats = [category]
    category_keywords = _CATEGORY_NAME_KEYWORDS.get(category, [])

    requested_top_k = max(1, int(top_k))
    index_top_k = min(1000, max(200, requested_top_k * int(os.getenv("PRODUCT_VECTOR_PREFETCH_MULTIPLIER", "10"))))
    driver = get_driver()

    vector_query_started = time.perf_counter()
    with driver.session() as session:
        if target_cats and os.getenv("PRODUCT_USE_LEGACY_CATEGORY_SCAN", "false").lower() == "true":
            result = session.run("""
                MATCH (node:Product)
                WHERE (
                    node.category IN $target_cats
                    OR any(
                        keyword IN $category_keywords
                        WHERE toLower(coalesce(node.name, ''))
                            CONTAINS toLower(keyword)
                    )
                )
                  AND node.embedding IS NOT NULL
                WITH
                    node,
                    vector.similarity.cosine(
                        node.embedding,
                        $embedding
                    ) AS score
                RETURN
                    elementId(node)                  AS id,
                    node.name                        AS name,
                    node.brand                       AS brand,
                    node.category                    AS category,
                    node.price                       AS price,
                    node.source                      AS source,
                    coalesce(node.is_partner, false) AS is_partner,
                    node.ingredients_list            AS ingredients_list,
                    coalesce(node.review_score, node.rating, 0.5) AS review_score,
                    score
                ORDER BY score DESC
                LIMIT $top_k
            """,
                target_cats=target_cats,
                category_keywords=category_keywords,
                embedding=vec,
                top_k=top_k,
            )
        else:
            result = session.run("""
                CALL db.index.vector.queryNodes(
                    'product_vector_index',
                    $index_top_k,
                    $embedding
                )
                YIELD node, score
                WHERE $target_cats IS NULL
                   OR node.category IN $target_cats
                   OR any(
                       keyword IN $category_keywords
                       WHERE toLower(coalesce(node.name, '')) CONTAINS toLower(keyword)
                   )
                RETURN
                    elementId(node)                  AS id,
                    node.name                        AS name,
                    node.brand                       AS brand,
                    node.category                    AS category,
                    node.price                       AS price,
                    node.source                      AS source,
                    coalesce(node.is_partner, false) AS is_partner,
                    node.ingredients_list            AS ingredients_list,
                    coalesce(node.review_score, node.rating, 0.5) AS review_score,
                    score
                ORDER BY score DESC
                LIMIT $top_k
            """,
                embedding=vec,
                top_k=top_k,
                index_top_k=index_top_k,
                target_cats=target_cats,
                category_keywords=category_keywords,
            )

        candidates = _normalize_catalog_prices([dict(r) for r in result])
    observe_pipeline_stage(
        "product",
        "vector_candidate_query",
        vector_query_started,
    )

    return candidates


def product_search_by_brands(
    brands: list[str],
    category: str = None,
    limit: int = 100,
) -> list:
    """
    使用者明確指定品牌時，品牌是 hard constraint。

    只查正式 Product catalog，不查 UserProduct。
    brand 欄位或商品名稱只要包含指定品牌即可。
    找不到時回傳空列表，不自動改推其他品牌。
    """
    normalized_brands = [
        str(brand).strip().casefold()
        for brand in (brands or [])
        if str(brand).strip()
    ]

    if not normalized_brands:
        return []

    driver = get_driver()

    with driver.session() as session:
        result = session.run("""
            MATCH (node:Product)
            WHERE any(
                brand IN $brands
                WHERE
                    toLower(coalesce(node.brand, '')) CONTAINS brand
                    OR toLower(coalesce(node.name, '')) CONTAINS brand
            )
            RETURN
                elementId(node)                  AS id,
                node.name                        AS name,
                node.brand                       AS brand,
                node.category                    AS category,
                node.price                       AS price,
                node.source                      AS source,
                coalesce(node.is_partner, false) AS is_partner,
                node.ingredients_list            AS ingredients_list,
                coalesce(node.review_score, node.rating, 0.5) AS review_score,
                1.0                              AS score
            ORDER BY node.name
            LIMIT $limit
        """, brands=normalized_brands, limit=limit)

        candidates = _normalize_catalog_prices([dict(r) for r in result])

    # 明確指定 category 時仍保留 category hard constraint。
    if category and category != "不明":
        target_cats = CATEGORY_MAP.get(category, [category])
        candidates = [
            product
            for product in candidates
            if product.get("category") in target_cats
        ]

    return candidates


# ──────────────────────────────────────────
# Step 2a：Partner 商品 → graph_search
# ──────────────────────────────────────────

def _enrich_partner_products(partner_ids: list, skin_type: str) -> dict:
    """Partner 商品走 Knowledge Graph 六條邊查詢"""
    if not partner_ids:
        return {"ingredients": [], "warnings": [], "risks": [],
                "product_suits": [], "suitable_concerns": [],
                "risk_warns": [], "regulations": [], "conflicts": []}
    try:
        return graph_search(partner_ids, user_skin_type=skin_type)
    except Exception as e:
        _log("graph_search", f"失敗：{e}")
        return {"ingredients": [], "warnings": [], "risks": [],
                "product_suits": [], "suitable_concerns": [],
                "risk_warns": [], "regulations": [], "conflicts": []}


# ──────────────────────────────────────────
# Step 2b：External 商品 → TAIDE 抽取成分
# ──────────────────────────────────────────

def _extract_ingredients_taide(product_name: str, ing_list: list) -> list:
    """用 TAIDE 從 ingredients_list 抽取成分關鍵字"""
    if not ing_list:
        return []
    raw = "、".join(ing_list[:10])
    try:
        resp = requests.post(
            f"{TAIDE_URL}/chat/completions",
            json={
                "model": "taide-12b",
                "messages": [
                    {
                        "role": "system",
                        "content": "你是化妝品成分分析專家。從以下文字中抽取成分名稱，只輸出成分名稱列表（用頓號分隔），不超過5個，不要其他說明。"
                    },
                    {
                        "role": "user",
                        "content": f"商品：{product_name}\n文字：{raw}"
                    }
                ],
                "max_tokens": 60,
                "temperature": 0.0,
            },
            timeout=15,
        )
        text = resp.json()["choices"][0]["message"]["content"].strip()
        ings = [i.strip() for i in text.replace('，', '、').split('、') if i.strip()]
        return ings[:5]
    except Exception:
        return _clean_ingredients(ing_list)


def _extract_ingredients_batch_taide(products: list) -> dict[int, list]:
    """Extract ingredients for up to five products in one model call."""
    import json as _json

    results: dict[int, list] = {}
    rows = []
    for index, product in enumerate(products[:5]):
        raw_list = product.get("ingredients_list") or []
        fallback = _clean_ingredients(raw_list)[:5]
        results[index] = fallback
        if raw_list:
            rows.append({
                "id": index,
                "name": product.get("name", ""),
                "ingredients": raw_list[:10],
            })

    mode = os.getenv(
        "PRODUCT_INGREDIENT_EXTRACTOR",
        "deterministic",
    ).strip().lower()
    if mode == "deterministic" or not rows:
        return results

    try:
        resp = requests.post(
            f"{TAIDE_URL}/chat/completions",
            json={
                "model": "taide-12b",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "你是化妝品成分分析專家。請為每個商品抽取最多5個成分名稱。"
                            "只輸出 JSON 物件，key 必須是商品 id 字串，value 是成分名稱陣列。"
                            "不要輸出說明文字。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": _json.dumps(rows, ensure_ascii=False),
                    },
                ],
                "max_tokens": int(
                    os.getenv("PRODUCT_INGREDIENT_MAX_TOKENS", "300")
                ),
                "temperature": 0.0,
            },
            timeout=float(
                os.getenv("PRODUCT_INGREDIENT_TIMEOUT_SECONDS", "30")
            ),
        )
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"].strip()
        start = text.find("{")
        if start < 0:
            raise ValueError("TAIDE batch response did not contain a JSON object")
        parsed, _ = _json.JSONDecoder().raw_decode(text[start:])

        for index in range(min(5, len(products))):
            values = parsed.get(str(index), [])
            cleaned = _clean_ingredients(values)[:5]
            if cleaned:
                results[index] = cleaned
    except Exception as error:
        _log("INGREDIENT_BATCH", f"批次抽取失敗，使用既有成分資料：{error}")

    return results


# ──────────────────────────────────────────
# Step 3：A2A → 知識庫 Agent（查法規）
# ──────────────────────────────────────────

def _a2a_knowledge_query(ingredients: list, concerns: list, category: str) -> dict:
    """
    A2A 呼叫知識庫 Agent
    取得 allowed_claims / banned_claims / ingredient_benefits
    """
    try:
        from agents.knowledge.knowledge_agent import run as knowledge_agent_run
        result = knowledge_agent_run(
            user_query=f"這些成分{'、'.join(ingredients[:3])}用於{category}，有什麼需要注意的？",
            is_a2a=True,
            user_skin_type="normal",
        )
        payload = result.get("payload", {})
        return {
            "allowed_claims":      payload.get("allowed_claims", []),
            "banned_claims":       payload.get("banned_claims", []),
            "ingredient_benefits": payload.get("ingredient_benefits", {}),
        }
    except Exception as e:
        _log("A2A", f"知識庫 Agent 查詢失敗（略過）：{e}")
        return {"allowed_claims": [], "banned_claims": [], "ingredient_benefits": {}}


# ──────────────────────────────────────────
# 主流程：run()
# ──────────────────────────────────────────

def _product_series_key(name: str) -> str:
    """
    將同系列的色號／香味／容量 variant 歸到同一主商品。

    例：
    ALLIE 持采亮化UV防曬水凝乳(裸肌香檸茶香)
    ALLIE 持采亮化UV防曬水凝乳(光肌茉桃香)
    -> 同一 series key

    不會移除一般功能名稱，例如：
    B:ample ... -透亮
    B:ample ... -緊緻
    仍會視為不同產品。
    """
    value = str(name or "").strip().lower()

    # 品牌名稱格式差異
    value = re.sub(
        r"mentholatum",
        "",
        value,
        flags=re.I,
    )

    # 同義品類名稱
    value = value.replace(
        "潔面乳",
        "洗面乳",
    )

    # 尾端括號通常是色號、香味、限定款、MINI 等 variant。
    value = re.sub(
        r"[（(][^（）()]{1,50}[）)]\s*$",
        "",
        value,
    )

    # 明確色號標示。
    value = re.sub(
        r"(?:色號|shade)\s*[:#]?\s*[0-9a-z_-]+\s*$",
        "",
        value,
        flags=re.I,
    )

    value = re.sub(
        r"#\s*[0-9a-z_-]+\s*$",
        "",
        value,
        flags=re.I,
    )

    # 容量 / 包裝數量不應形成不同主商品。
    value = re.sub(
        r"\d+(?:\.\d+)?\s*(ml|g|枚|片|入|盒)\s*$",
        "",
        value,
        flags=re.I,
    )

    # 最後只留可比較字元。
    value = re.sub(
        r"[^0-9a-z\u4e00-\u9fff]+",
        "",
        value,
    )

    return value



def _product_rank_key(
    product: dict,
    warned_ids: set,
    budget_val: float = None,
    personalization_applied: bool = False,
) -> tuple:
    """Rank commercial partnership only after user relevance signals."""
    base = (
        1 if product.get("id") in warned_ids else 0,
        1 if (
            budget_val
            and (product.get("price") or 0) > budget_val
        ) else 0,
        -product.get("concern_hits", 0),
    )
    if personalization_applied:
        base += (-product.get("personalization_score", 0),)
    return base + (
        -product.get("score", 0),
        0 if product.get("is_partner") else 1,
    )


def run(
    intent: IntentParseResult,
    disliked_ingredients: list = None,
    memory_context: str = "",
    preference_context: dict = None,
    excluded_product_ids: list = None,
) -> dict:
    """
    藥妝保養品推薦主流程（含內部 Orchestration）

    決策流程：
    search → 分流(partner/external) → A2A知識庫(有成分才查) → 過濾
    → 排序(警告→預算→partner→分數) → 文案 → 輸出
    """
    disliked_ingredients = disliked_ingredients or []
    excluded_product_ids = {str(product_id) for product_id in (excluded_product_ids or [])}

    query     = ' '.join(intent.query_expansion) if intent.query_expansion else intent.raw_query
    # 品類詞強制注入（intent_parser 的 expansion 不一定帶品類，漏了會撈到隔壁品類）
    _cat = intent.product_category.value
    if _cat and _cat != '不明' and _cat not in query:
        query = f"{query} {_cat} {_cat}"
        _log("STEP1", f"品類詞注入：{_cat}")
    category  = intent.product_category.value if intent.product_category.value != "不明" else None
    skin_type = intent.skin_type.value if intent.skin_type.value != "unknown" else None
    concerns  = intent.concern or []
    budget_val = _parse_budget(getattr(intent, 'budget_range', None))

    _log("STEP1", f"向量搜尋：query={query[:30]}, category={category}, budget={budget_val}")

    # ── Step 1：向量搜尋 ──
    stage_started = time.perf_counter()
    explicit_brands = [
        str(brand).strip()
        for brand in (getattr(intent, "brand_preference", None) or [])
        if str(brand).strip()
    ]

    if explicit_brands:
        _log(
            "STEP1",
            f"品牌 hard constraint：{explicit_brands}",
        )
        candidates = product_search_by_brands(
            explicit_brands,
            category=category,
            limit=100,
        )
    else:
        candidates = product_search(
            query,
            category=category,
            top_k=int(os.getenv("PRODUCT_CANDIDATE_POOL_SIZE", "40")),
        )
    candidates = filter_unseen_products(candidates, excluded_product_ids)
    observe_pipeline_stage(
        "product",
        "vector_search",
        stage_started,
    )

    # 品類已在 retrieval 層使用 category hard constraint，
    # 不再以商品名稱做第二次猜測式過濾。

    if not candidates:
        if explicit_brands:
            from tools.search.product_web_search import search_named_product

            web_result = search_named_product(
                intent.raw_query,
                skin_type=skin_type or "unknown",
                concerns=concerns,
                category=category,
                brand_hint="、".join(explicit_brands),
                max_results=3,
            )
            if web_result.get("products"):
                _log(
                    "WEB_FALLBACK",
                    "指定品牌不在本地商品庫，改用網路來源",
                )
                return web_result

            brand_text = "、".join(explicit_brands)
            return {
                "products": [],
                "graph_summary": "",
                "warnings": [],
                "total_candidates": 0,
                "message": (
                    f"目前商品資料庫中找不到符合「{brand_text}」品牌條件的商品。"
                    "我不會自動改推其他品牌。"
                    "如果你願意，我可以幫你取消品牌限制，改找其他符合需求的商品。"
                ),
            }

        return {
            "products": [],
            "graph_summary": "",
            "warnings": [],
            "total_candidates": 0,
            "message": "找不到符合條件的保養品，請試試調整搜尋條件。",
        }

    # ── Step 2：分流 partner / external ──
    partner_products  = [p for p in candidates if p.get('is_partner')]
    external_products = [p for p in candidates if not p.get('is_partner')]
    partner_ids       = [p['id'] for p in partner_products]
    all_ids           = [p['id'] for p in candidates]

    _log("STEP2", f"partner={len(partner_products)} 筆 / external={len(external_products)} 筆")

    # Step 2a：Partner 商品走 graph_search
    stage_started = time.perf_counter()
    graph_result = _enrich_partner_products(
        partner_ids or all_ids[:10],
        skin_type,
    )
    observe_pipeline_stage(
        "product",
        "neo4j_enrichment",
        stage_started,
    )

    # Step 2b：External 商品成分一次批次處理，避免最多 5 次串行模型呼叫。
    stage_started = time.perf_counter()
    batched_ingredients = _extract_ingredients_batch_taide(
        external_products[:5]
    )
    observe_pipeline_stage(
        "product",
        "ingredient_batch",
        stage_started,
    )
    for index, product in enumerate(external_products[:5]):
        product["extracted_ingredients"] = batched_ingredients.get(
            index,
            [],
        )

    # ── Step 3：A2A → 知識庫 Agent（有成分才查）──
    all_ingredients = list({
        i['ingredient_name_zh']
        for i in graph_result.get('ingredients', [])
        if i.get('ingredient_name_zh')
    })
    for p in external_products[:5]:
        all_ingredients.extend(p.get('extracted_ingredients', []))
    all_ingredients = list(set(all_ingredients))[:8]

    # A2A 統一由 tools/agent/product_knowledge_orchestrator 包裝層負責，
    # 此處不再直接呼叫知識庫，避免同一輪推薦重複 A2A
    _log("STEP3", f"成分彙整完成（{len(all_ingredients)} 項），A2A 交由包裝層處理")
    knowledge_result = {"allowed_claims": [], "banned_claims": [], "ingredient_benefits": {}}

    # ── Step 4：過濾禁忌成分 ──
    global_warnings = graph_result.get('warnings', [])

    if disliked_ingredients:
        filtered_ids = set()
        for ing in graph_result.get('ingredients', []):
            ing_zh = ing.get('ingredient_name_zh', '')
            ing_en = ing.get('ingredient_name_en', '').lower()
            for disliked in disliked_ingredients:
                if disliked in ing_zh or disliked.lower() in ing_en:
                    pid = ing.get('product_id', '')
                    if pid:
                        filtered_ids.add(pid)
        candidates = [p for p in candidates if p['id'] not in filtered_ids]
        _log("STEP4", f"過濾禁忌成分後剩 {len(candidates)} 筆")

    # ── Step 5：排序（安全/預算 → 需求 → 個人化/語意 → partner 同分優先）──
    warned_ids = set()
    for w in global_warnings:
        for p in candidates:
            warned_ids.add(p['id'])

    if budget_val:
        over_budget = sum(1 for p in candidates if (p.get('price') or 0) > budget_val)
        _log("STEP5", f"預算 {budget_val} 元，{over_budget} 筆超預算往後排")

    # concern 匹配：商品名稱含訴求關鍵字 + graph suitable_concerns 命中
    CONCERN_SYNONYM = {
        '保濕': ['保濕', '補水', '鎖水', '水潤'],
        '抗痘': ['抗痘', '痘', '粉刺', '痘痘'],
        '控油': ['控油', '去油', '油光', '出油'],
        '美白': ['美白', '亮白', '提亮', '淡斑'],
        '舒敏': ['舒敏', '舒緩', '低敏', '溫和'],
        '修護': ['修護', '修復', '屏障'],
        '抗老': ['抗老', '緊緻', '撫紋', '彈力'],
    }
    suit_map = {}
    for sc in graph_result.get('suitable_concerns', []):
        pid = sc.get('product_id')
        if pid:
            suit_map.setdefault(pid, set()).add(str(sc.get('concern_name_zh', '')))

    def _concern_hits(p):
        hits = 0
        name = p.get('name', '')
        suits = suit_map.get(p['id'], set())
        for c in concerns:
            kws = CONCERN_SYNONYM.get(c, [c])
            if any(kw in name for kw in kws):
                hits += 1
            if any(any(kw in s for kw in kws) for s in suits):
                hits += 1
        return hits

    for p in candidates:
        p['concern_hits'] = _concern_hits(p)

    personalization_applied = _apply_personalization_scores(
        candidates,
        preference_context,
        warned_ids,
        explicit_brands=getattr(intent, "brand_preference", None),
    )

    if personalization_applied:
        candidates.sort(
            key=lambda p: _product_rank_key(
                p,
                warned_ids,
                budget_val,
                personalization_applied=True,
            )
        )
        _log(
            "STEP5",
            "已套用消費人格排序："
            + str((preference_context or {}).get("customer_type_label") or ""),
        )
    else:
        candidates.sort(
            key=lambda p: _product_rank_key(
                p,
                warned_ids,
                budget_val,
            )
        )

    # ── Step 5.5：近似商品名稱去重 ──
    #
    # 同系列不同資料來源常會有：
    # Mentholatum曼秀雷敦 / 曼秀雷敦
    # 洗面乳 / 潔面乳
    # 容量尾碼
    #
    # 避免前五名被同一商品系列佔滿。
    # 同系列商品依 series key 去重。
    # candidates 已完成排序，因此保留排序最高的 variant。

    deduped = []
    seen_names = set()

    for product in candidates:
        normalized_name = _product_series_key(
            product.get("name", "")
        )

        if (
            normalized_name
            and normalized_name in seen_names
        ):
            continue

        seen_names.add(
            normalized_name
        )
        deduped.append(
            product
        )

    if len(deduped) != len(candidates):
        _log(
            "STEP5.5",
            f"近似商品去重：{len(candidates)}→{len(deduped)}",
        )

    candidates = deduped


    # ── Step 6：生成合規文案 ──
    output_products = []
    for p in candidates[:5]:
        # 成分來源：partner 用 graph_search 結果，external 用 TAIDE 抽取
        if p.get('is_partner'):
            ing_for_copy = [
                i['ingredient_name_zh']
                for i in graph_result.get('ingredients', [])
                if i.get('product_id') == p['id'] and i.get('ingredient_name_zh')
            ][:5]
        else:
            ing_for_copy = p.get('extracted_ingredients') or \
                           _clean_ingredients(p.get('ingredients_list') or [])

        # 文案改由批次生成（迴圈後一次 TAIDE 呼叫），這裡先填 fallback
        ing_str     = "、".join(ing_for_copy[:3]) if ing_for_copy else "多種保養成分"
        concern_str = "、".join(concerns[:2]) if concerns else "日常保養"
        copy_text   = ""

        name_text = p.get('name', '')

        matched_claim_terms = []
        for concern in concerns:
            for keyword in CONCERN_SYNONYM.get(concern, [concern]):
                if keyword and keyword in name_text:
                    matched_claim_terms.append(keyword)

        # 去重但保留順序
        matched_claim_terms = list(
            dict.fromkeys(matched_claim_terms)
        )[:4]

        output_products.append({
            'id':          p['id'],
            'name':        name_text,
            'brand':       str(p.get('brand') or '').strip() or '未標示',
            'category':    p.get('category', ''),
            'price':       p.get('price', 0),
            'copy':        copy_text,
            'is_partner':  p.get('is_partner', False),
            'score':       round(p.get('score', 0), 3),
            'ingredients': ing_for_copy,
            'concern_hits': p.get('concern_hits', 0),
            'matched_claim_terms': matched_claim_terms,
            'over_budget': bool(
                budget_val
                and (p.get('price') or 0) > budget_val
            ),
            'personalization_score': p.get('personalization_score'),
        })

    # 一次 TAIDE 呼叫批次生成文案與排序理由。
    # 不生成商品間比較，避免回覆出現「和上一款相比」。
    stage_started = time.perf_counter()
    output_products = _batch_generate_rank_content(
        output_products,
        skin_type or 'unknown',
        concerns,
        global_warnings,
        memory_context=memory_context,
    )
    observe_pipeline_stage(
        "product",
        "batch_copy_generation",
        stage_started,
    )

    _log("OUTPUT", f"輸出 {len(output_products)} 筆商品")

    return {
        "products":         output_products,
        "graph_summary":    format_graph_result(graph_result),
        "warnings":         global_warnings,
        "knowledge_result": knowledge_result,
        "total_candidates": len(candidates),
        "personalization_applied": personalization_applied,
        "customer_type": (
            (preference_context or {}).get("customer_type")
            if personalization_applied
            else None
        ),
    }
# ──────────────────────────────────────────
# 批次生成：排序理由 + 商品比較 + 文案（一次 TAIDE 呼叫）
# ──────────────────────────────────────────

def _batch_generate_rank_content(
    products: list,
    skin_type: str,
    concerns: list,
    warnings: list,
    memory_context: str = "",
) -> list:
    """一次 TAIDE 呼叫為全部商品生成 copy；失敗填 fallback 文案。"""
    import json as _json
    import requests as _req

    skin_map = {"oily": "油性肌", "dry": "乾性肌", "sensitive": "敏感肌",
                "combination": "混合肌", "normal": "中性肌"}
    skin_label = skin_map.get(
        skin_type,
        "膚質尚未確認",
    )
    concern_str = "、".join(concerns[:3]) if concerns else "日常保養"

    def _fill_fallback():
        for p in products:
            ingredients = [
                str(x).strip()
                for x in (p.get("ingredients") or [])
                if str(x).strip()
            ]

            ing_str = "、".join(ingredients[:3])

            if not p.get("copy"):
                if ing_str:
                    p["copy"] = (
                        f"商品資料標示含{ing_str}。"
                        f"本輪需求為{concern_str}，"
                        "可作為進一步比較的候選。"
                    )
                else:
                    p["copy"] = (
                        f"此商品與{concern_str}搜尋條件相符，"
                        "但目前成分資料不足，"
                        "建議搭配商品完整標示一起確認。"
                    )

            # 每個商品依自己的 evidence 產生不同 fallback reason
            reason_parts = []

            if p.get("concern_hits", 0) > 0 and concern_str:
                reason_parts.append(
                    f"與「{concern_str}」需求有直接匹配"
                )

            if ing_str:
                reason_parts.append(
                    f"商品資料標示含{'、'.join(ingredients[:2])}"
                )

            if p.get("is_partner"):
                reason_parts.append(
                    "可取得較完整的商品關聯資料"
                )

            if p.get("over_budget"):
                reason_parts.append(
                    "價格超出目前預算，排序已往後調整"
                )

            if not reason_parts:
                reason_parts.append(
                    "依商品類別與搜尋相似度排序"
                )

            p["recommendation_reason"] = "；".join(reason_parts)
            p.pop("vs_prev", None)
    if os.getenv("PRODUCT_COPY_USE_LLM", "0").strip().lower() not in {
        "1", "true", "yes", "on",
    }:
        _fill_fallback()
        _log(
            "BATCH_COPY_FAST_PATH",
            "使用資料庫證據產生商品文案，跳過額外 TAIDE 呼叫",
        )
        return products

    lines = []
    for i, p in enumerate(products):
        ing = (
            "、".join((p.get("ingredients") or [])[:4])
            or "未標示"
        )

        claim_terms = (
            "、".join(
                p.get("matched_claim_terms") or []
            )
            or "無"
        )

        lines.append(
            "\n".join([
                f"商品{i+1}",
                f"名稱：{p.get('name', '')}",
                f"品牌：{p.get('brand', '') or '未標示'}",
                f"品類：{p.get('category', '')}",
                f"價格：NT${p.get('price', 0)}",
                f"成分資料：{ing}",
                f"商品名稱明確命中的需求詞：{claim_terms}",
                f"需求命中數：{p.get('concern_hits', 0)}",
                f"合作商品：{'是' if p.get('is_partner') else '否'}",
                f"超出預算：{'是' if p.get('over_budget') else '否'}",
            ])
        )

    product_block = "\n\n".join(lines)
    warning_note  = f"\n共同注意事項：{'；'.join(warnings[:2])}" if warnings else ""
    memory_note = (memory_context or "").strip()[:6000]

    system_prompt = (
        "你是台灣藥妝文案專家，熟悉衛福部化妝品法規。\n"
        "禁用詞：治療、醫治、消炎、殺菌、抗菌、醫師推薦、消除痘痘。\n"
        f"使用者膚質：{skin_label}，訴求：{concern_str}。{warning_note}\n\n"
        "以下是這位使用者與本輪問題相關的歷史紀錄，只能在相關時參考；"
        "本輪明確描述優先，不可捏造紀錄，也不可向使用者提到資料庫或記憶系統：\n"
        f"{memory_note or '沒有可用的相關歷史紀錄'}\n\n"
        "若歷史顯示使用者曾不喜歡、使用不適或明確拒絕某商品/成分，"
        "不得把該項寫成正面首選；若曾購買或使用過，可在文案中自然承接。\n\n"
        "為下列每個商品依序輸出 JSON 陣列，每筆格式：\n"
        '{"copy": "推薦文案，50-70字，親切自然，只能根據已提供的商品資料撰寫，以句號或驚嘆號完整收尾"}\n'
        "禁止輸出商品間比較，也禁止出現「和上一款相比」或「與前一名相比」。\n"
        "重要事實限制：\n"
        "1. 不得自行產生、修改或推測價格、折扣、百分比、容量、排名、評分或銷量。\n"
        "2. 不得捏造未提供的成分。\n"
        "3. 不得因商品名稱自行推測成分功效。\n"
        "4. 膚質若是「膚質尚未確認」，不得宣稱商品適合使用者的特定膚質。\n"
        "只輸出完整合法的 JSON 陣列（所有引號閉合、以]結尾），不要任何其他文字。"
    )

    try:
        resp = _req.post(
            f"{TAIDE_URL}/chat/completions",
            json={"model": "taide-12b",
                  "messages": [{"role": "system", "content": system_prompt},
                               {"role": "user", "content": product_block}],
                  "max_tokens": int(
                      os.getenv("PRODUCT_COPY_MAX_TOKENS", "600")
                  ),
                  "temperature": 0.3},
            timeout=float(
                os.getenv("PRODUCT_COPY_TIMEOUT_SECONDS", "60")
            ),
        )
        resp.raise_for_status()
        text = resp.json()["choices"][0]["message"]["content"].strip()
        start = text.find('['); end = text.rfind(']') + 1
        try:
            items = _json.loads(text[start:end])
        except Exception:
            import re as _re
            items = []
            for mm in _re.finditer(r'\{[^{}]*\}', text):
                try:
                    items.append(_json.loads(mm.group()))
                except Exception:
                    pass
            if not items:
                raise
        for p, item in zip(products, items):
            if item.get('copy'):
                copy_text = str(item['copy'])
                for marker in (
                    '和上一款相比：', '和上一款相比:',
                    '與上一款相比：', '與上一款相比:',
                    '與前一名相比：', '與前一名相比:',
                ):
                    if marker in copy_text:
                        copy_text = copy_text.split(marker, 1)[0].rstrip()
                        break
                copy_text = re.sub(r"[|｜]+", "，", copy_text)
                copy_text = re.sub(
                    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF]",
                    "",
                    copy_text,
                )
                p['copy'] = copy_text[:120]
            p.pop('vs_prev', None)
        _fill_fallback()   # TAIDE 少給幾筆時補齊

        _log("BATCH_COPY", f"批次生成成功 {len(items)} 筆（1 次 TAIDE 呼叫）")
    except Exception as e:
        _log("BATCH_COPY", f"批次生成失敗，用 fallback：{e}")
        _fill_fallback()
    return products


if __name__ == '__main__':
    from schemas.intent import (
        IntentParseResult, IntentType, SkinType,
        ProductCategory, TexturePreference
    )

    print("=== 測試 1：乾肌找保濕面膜（預算300）===")
    r1 = run(IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.DRY,
        concern=['保濕'],
        product_category=ProductCategory.MASK,
        texture_preference=TexturePreference.UNKNOWN,
        query_expansion=['保濕', '補水', '鎖水', '乾燥', '面膜'],
        raw_query='乾肌找保濕面膜，預算300以內',
        ambiguity_score=0.1,
        budget_range='300',
    ))
    for p in r1['products']:
        tag  = "⭐" if p['is_partner'] else "  "
        over = " 💸超預算" if p.get('over_budget') else ""
        print(f"  {tag}[{p['score']}] {p['name']} | NT${p['price']}{over}")
        print(f"     文案：{p.get('copy','')}")

    print("\n=== 測試 2：敏感肌精華液（過濾維他命C）===")
    r2 = run(IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.SENSITIVE,
        concern=['舒敏', '保濕'],
        product_category=ProductCategory.SERUM,
        texture_preference=TexturePreference.UNKNOWN,
        query_expansion=['敏感肌', '舒緩', '低刺激', '精華液'],
        raw_query='敏感肌找舒緩精華液',
        ambiguity_score=0.1,
    ), disliked_ingredients=['維他命C'])
    for p in r2['products']:
        tag = "⭐" if p['is_partner'] else "  "
        print(f"  {tag}[{p['score']}] {p['name']} | NT${p['price']}")
        print(f"     文案：{p.get('copy','')}")

    print("\n=== 測試 3：油性肌抗痘洗面乳 ===")
    r3 = run(IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.OILY,
        concern=['抗痘', '控油'],
        product_category=ProductCategory.CLEANSER,
        texture_preference=TexturePreference.UNKNOWN,
        query_expansion=['痘痘', '粉刺', '控油', '出油', '洗面乳'],
        raw_query='油性肌抗痘洗面乳',
        ambiguity_score=0.05,
    ))
    for p in r3['products']:
        tag = "⭐" if p['is_partner'] else "  "
        print(f"  {tag}[{p['score']}] {p['name']} | NT${p['price']}")
        print(f"     文案：{p.get('copy','')}")

    if _driver:
        _driver.close()
