"""
藥妝保養品推薦 Agent — 內部 Orchestration 版本

內部決策流程：
1. 向量搜尋（Neo4j）
2. 商品分流：partner → graph_search / external → TAIDE 成分抽取
3. A2A → 知識庫 Agent（有成分才查，查法規 allowed/banned claims）
4. 過濾禁忌成分
5. 排序（警告往後 → 超預算往後 → partner 優先 → 分數高）
6. copywriting_tool 生成合規文案
7. 回傳結構化推薦列表
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

import os
import re
import warnings
import requests
warnings.filterwarnings("ignore")

from FlagEmbedding import BGEM3FlagModel
from neo4j import GraphDatabase
from schemas.intent import IntentParseResult
from tools.search.graph_search import graph_search, format_graph_result
from tools.agent.copywriting_tool import generate_copy
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI      = "neo4j+s://d0b78ab0.databases.neo4j.io"
NEO4J_USER     = "neo4j"
NEO4J_PASSWORD = "CaVJsgxF6c7nZRyodi8nQt5FRhnSbFy3c5uQcVFlwhA"
TAIDE_URL      = os.getenv("TAIDE_BASE_URL", "http://localhost:8000/v1")

CATEGORY_MAP = {
    "面膜":    ["面膜"],
    "精華液":  ["精華液"],
    "化妝水":  ["化妝水"],
    "乳液":    ["乳液"],
    "洗面乳":  ["洗面乳"],
    "防曬乳":  ["防曬乳"],
    "保濕棉片":["保濕棉片"],
    "不明":    None,
}

_model  = None
_driver = None


# ──────────────────────────────────────────
# 基礎工具
# ──────────────────────────────────────────

def get_model():
    global _model
    if _model is None:
        _model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)
    return _model


def get_driver():
    global _driver
    if _driver is None:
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


def _log(stage: str, msg: str):
    print(f"[ProductAgent/{stage}] {msg}")


# ──────────────────────────────────────────
# Step 1：Neo4j 向量搜尋
# ──────────────────────────────────────────

def product_search(query: str, category: str = None, top_k: int = 30) -> list:
    model = get_model()
    vec = model.encode([query])['dense_vecs'][0].tolist()

    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            CALL db.index.vector.queryNodes('product_vector_index', $top_k, $embedding)
            YIELD node, score
            RETURN
                elementId(node)                  AS id,
                node.name                        AS name,
                node.brand                       AS brand,
                node.category                    AS category,
                node.price                       AS price,
                coalesce(node.is_partner, false) AS is_partner,
                node.ingredients_list            AS ingredients_list,
                score
            ORDER BY score DESC
        """, embedding=vec, top_k=top_k)
        candidates = [dict(r) for r in result]

    # Python 端 category 過濾
    if category and category != "不明":
        target_cats = CATEGORY_MAP.get(category, [category])
        if target_cats:
            filtered = [p for p in candidates if p.get('category') in target_cats]
            if len(filtered) < 5:
                general = [
                    p for p in candidates
                    if p.get('category') == '臉部保養'
                    and p['id'] not in {f['id'] for f in filtered}
                ]
                filtered = filtered + general[:5 - len(filtered)]
            candidates = filtered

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

def run(intent: IntentParseResult, disliked_ingredients: list = None) -> dict:
    """
    藥妝保養品推薦主流程（含內部 Orchestration）

    決策流程：
    search → 分流(partner/external) → A2A知識庫(有成分才查) → 過濾
    → 排序(警告→預算→partner→分數) → 文案 → 輸出
    """
    disliked_ingredients = disliked_ingredients or []

    query     = ' '.join(intent.query_expansion) if intent.query_expansion else intent.raw_query
    category  = intent.product_category.value if intent.product_category.value != "不明" else None
    skin_type = intent.skin_type.value if intent.skin_type.value != "unknown" else None
    concerns  = intent.concern or []
    budget_val = _parse_budget(getattr(intent, 'budget_range', None))

    _log("STEP1", f"向量搜尋：query={query[:30]}, category={category}, budget={budget_val}")

    # ── Step 1：向量搜尋 ──
    candidates = product_search(query, category=category, top_k=30)
    if not candidates:
        return {
            "products": [], "graph_summary": "",
            "warnings": [], "total_candidates": 0,
            "message": "找不到符合條件的保養品，請試試調整搜尋條件。",
        }

    # ── Step 2：分流 partner / external ──
    partner_products  = [p for p in candidates if p.get('is_partner')]
    external_products = [p for p in candidates if not p.get('is_partner')]
    partner_ids       = [p['id'] for p in partner_products]
    all_ids           = [p['id'] for p in candidates]

    _log("STEP2", f"partner={len(partner_products)} 筆 / external={len(external_products)} 筆")

    # Step 2a：Partner 商品走 graph_search
    graph_result = _enrich_partner_products(partner_ids or all_ids[:10], skin_type)

    # Step 2b：External 商品用 TAIDE 抽取成分（只處理前5筆）
    for p in external_products[:5]:
        raw_list = p.get('ingredients_list') or []
        if raw_list:
            p['extracted_ingredients'] = _extract_ingredients_taide(p['name'], raw_list)
        else:
            p['extracted_ingredients'] = []

    # ── Step 3：A2A → 知識庫 Agent（有成分才查）──
    all_ingredients = list({
        i['ingredient_name_zh']
        for i in graph_result.get('ingredients', [])
        if i.get('ingredient_name_zh')
    })
    for p in external_products[:5]:
        all_ingredients.extend(p.get('extracted_ingredients', []))
    all_ingredients = list(set(all_ingredients))[:8]

    if all_ingredients:
        _log("STEP3", f"A2A 知識庫查詢，成分：{all_ingredients[:5]}")
        knowledge_result = _a2a_knowledge_query(all_ingredients, concerns, category or '保養品')
    else:
        _log("STEP3", "無結構化成分，跳過 A2A 查詢")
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

    # ── Step 5：排序（警告往後 → 超預算往後 → partner 優先 → 分數高）──
    warned_ids = set()
    for w in global_warnings:
        for p in candidates:
            warned_ids.add(p['id'])

    if budget_val:
        over_budget = sum(1 for p in candidates if (p.get('price') or 0) > budget_val)
        _log("STEP5", f"預算 {budget_val} 元，{over_budget} 筆超預算往後排")

    candidates.sort(key=lambda p: (
        1 if p['id'] in warned_ids else 0,
        1 if (budget_val and (p.get('price') or 0) > budget_val) else 0,
        0 if p.get('is_partner') else 1,
        -p.get('score', 0)
    ))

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

        try:
            copy_text = generate_copy(
                product_name=p.get('name', ''),
                category=p.get('category', ''),
                ingredients=ing_for_copy,
                skin_type=skin_type or 'unknown',
                concerns=concerns,
                warnings=global_warnings,
            )
        except Exception as e:
            _log("STEP6", f"文案生成失敗：{e}")
            ing_str     = "、".join(ing_for_copy[:3]) if ing_for_copy else "多種保養成分"
            concern_str = "、".join(concerns[:2]) if concerns else "日常保養"
            copy_text   = f"蘊含{ing_str}，有效{concern_str}，適合日常使用。"

        output_products.append({
            'id':          p['id'],
            'name':        p.get('name', ''),
            'brand':       p.get('brand', ''),
            'category':    p.get('category', ''),
            'price':       p.get('price', 0),
            'copy':        copy_text,
            'is_partner':  p.get('is_partner', False),
            'score':       round(p.get('score', 0), 3),
            'ingredients': ing_for_copy,
            'over_budget': bool(budget_val and (p.get('price') or 0) > budget_val),
        })

    _log("OUTPUT", f"輸出 {len(output_products)} 筆商品")

    return {
        "products":         output_products,
        "graph_summary":    format_graph_result(graph_result),
        "warnings":         global_warnings,
        "knowledge_result": knowledge_result,
        "total_candidates": len(candidates),
    }


# ──────────────────────────────────────────
# 測試
# ──────────────────────────────────────────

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
    print(f"找到 {len(r1['products'])} 筆")
    for p in r1['products']:
        tag  = "⭐" if p['is_partner'] else "  "
        over = " 💸超預算" if p.get('over_budget') else ""
        print(f"  {tag}[{p['score']}] {p['name']} | NT${p['price']}{over}")
        print(f"     文案：{p['copy']}")
    print(f"Graph：\n{r1['graph_summary']}")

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
    print(f"找到 {len(r2['products'])} 筆（已過濾維他命C）")
    for p in r2['products']:
        tag = "⭐" if p['is_partner'] else "  "
        print(f"  {tag}[{p['score']}] {p['name']} | NT${p['price']}")
        print(f"     文案：{p['copy']}")
    print(f"警告：{r2['warnings']}")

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
    print(f"找到 {len(r3['products'])} 筆")
    for p in r3['products']:
        tag = "⭐" if p['is_partner'] else "  "
        print(f"  {tag}[{p['score']}] {p['name']} | NT${p['price']}")
        print(f"     文案：{p['copy']}")

    if _driver:
        _driver.close()