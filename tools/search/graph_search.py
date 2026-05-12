"""
Knowledge Graph RAG 查詢
沿著邊（edge）跨 collection 做多跳查詢

已建立的邊：
1. PRODUCT ──CONTAINS──→ INGREDIENT (via product_ingredients)
2. INGREDIENT ──HAS_RISK──→ RISK_RULE
3. RISK_RULE ──WARNS──→ SKIN_CONCERN (warns_skin_concerns)
4. PRODUCT ──SUITS──→ SKIN_CONCERN (suits_skin_concerns)
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from pymongo import MongoClient
from bson import ObjectId

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"


def graph_search(product_ids: list, user_skin_type: str = None) -> dict:
    """
    從商品出發，沿邊查詢成分、風險、膚質訴求

    Multi-hop 路徑：
    PRODUCT → INGREDIENT → RISK_RULE → SKIN_CONCERN
    PRODUCT → SKIN_CONCERN（直接邊）
    """
    client = MongoClient(MONGO_URI)
    db = client['cosmetic_rag']

    result = {
        'products': [],
        'ingredients': [],
        'risks': [],
        'skin_concerns': [],
        'warnings': [],
        'product_suits': [],
        'risk_warns': [],
    }

    # ── Hop 1：PRODUCT → INGREDIENT（via product_ingredients）──
    pi_docs = list(db['product_ingredients'].find(
        {'product_id': {'$in': product_ids}}
    ))

    ingredient_ids = []
    for pi in pi_docs:
        for m in pi.get('matched_ingredients', []):
            iid = m.get('ingredient_id')
            if iid and iid not in ingredient_ids:
                ingredient_ids.append(iid)
            result['ingredients'].append(m)

    # ── Hop 新增：PRODUCT → SKIN_CONCERN（直接邊）──
    for pid in product_ids:
        prod = db['products'].find_one(
            {'_id': pid},
            {'name': 1, 'suits_skin_concerns': 1, 'category': 1}
        )
        if prod and prod.get('suits_skin_concerns'):
            result['product_suits'].append({
                'product_id': pid,
                'product_name': prod.get('name', ''),
                'category': prod.get('category', ''),
                'suits': prod['suits_skin_concerns'],
            })

    if not ingredient_ids:
        client.close()
        return result

    # ── Hop 2：INGREDIENT → RISK_RULE（直接讀 ingredients 欄位）──
    try:
        obj_ids = [ObjectId(iid) for iid in ingredient_ids]
    except Exception:
        obj_ids = ingredient_ids

    ing_docs = list(db['ingredients'].find(
        {'_id': {'$in': obj_ids}},
        {'embedding': 0}
    ))

    for ing in ing_docs:
        ing_name_zh = ing.get('ingredient_name_zh', '')
        risks = ing.get('risks', [])
        avoid_for = ing.get('avoid_for', [])
        suitable_for = ing.get('suitable_for', [])

        # 收集風險
        if risks:
            result['risks'].append({
                'ingredient': ing_name_zh,
                'ingredient_en': ing.get('ingredient_name_en', ''),
                'risks': risks,
                'avoid_for': avoid_for,
                'suitable_for': suitable_for,
            })

        # Hop 3：檢查使用者膚質是否在禁忌清單
        if user_skin_type and avoid_for:
            skin_map = {
                'oily': ['oily_skin', 'acne_prone_skin'],
                'dry': ['dry_skin', 'very_dry_skin'],
                'sensitive': ['sensitive_skin', 'very_sensitive_skin', 'irritated_skin'],
                'combination': ['oily_skin'],
                'normal': [],
            }
            user_conditions = skin_map.get(user_skin_type, [user_skin_type])
            for cond in user_conditions:
                if cond in avoid_for:
                    result['warnings'].append(
                        f"{ing_name_zh} 不建議{user_skin_type}膚質使用（{cond}）"
                    )
                    break

        # 收集適合膚質
        if suitable_for:
            result['skin_concerns'].append({
                'ingredient': ing_name_zh,
                'suitable_for': suitable_for,
            })

    # ── Hop 3：RISK_RULE → SKIN_CONCERN（warns_skin_concerns）──
    # 找跟這些成分相關的 risk_rules
    risk_rules = list(db['risk_rules'].find(
        {'ingredient_ids': {'$in': ingredient_ids}},
        {'embedding': 0}
    ))

    for rule in risk_rules:
        warned = rule.get('warns_skin_concerns', [])
        if warned:
            result['risk_warns'].append({
                'rule_id': str(rule['_id']),
                'description': rule.get('description', ''),
                'risk_level': rule.get('risk_level', ''),
                'recommendation': rule.get('recommendation', ''),
                'warns_skin_concerns': warned,
            })

        # 額外警告：使用者膚質在 warns 清單裡
        if user_skin_type and warned:
            skin_concern_map = {
                'sensitive': 'concern_sensitive_skin',
                'dry': 'concern_dry_skin',
                'oily': 'concern_seborrhoea',
            }
            user_concern = skin_concern_map.get(user_skin_type)
            if user_concern and user_concern in warned:
                msg = f"[法規警告] {rule.get('description', '')}：{rule.get('recommendation', '')}"
                if msg not in result['warnings']:
                    result['warnings'].append(msg)

    client.close()
    return result


def format_graph_result(result: dict) -> str:
    """把 graph_search 結果格式化成 TAIDE 可讀的文字"""
    lines = []

    if result['ingredients']:
        names = list({i['ingredient_name_zh'] for i in result['ingredients'] if i.get('ingredient_name_zh')})
        lines.append(f"主要成分：{'、'.join(names)}")

    if result['product_suits']:
        for ps in result['product_suits']:
            concerns = [c.replace('concern_', '').replace('_', ' ') for c in ps['suits'][:3]]
            lines.append(f"適合訴求：{'、'.join(concerns)}")

    if result['warnings']:
        lines.append(f"注意事項：{'；'.join(result['warnings'])}")
    else:
        lines.append("無特殊禁忌")

    if result['risk_warns']:
        for rw in result['risk_warns'][:2]:
            lines.append(f"風險提示：{rw['description']}（{rw['recommendation']}）")

    return '\n'.join(lines)


if __name__ == '__main__':
    client = MongoClient(MONGO_URI)
    db = client['cosmetic_rag']

    # 抓前3筆有匹配成分的商品
    samples = list(db['product_ingredients'].find(
        {'match_count': {'$gt': 0}},
        {'product_id': 1, 'product_name': 1}
    ).limit(3))
    client.close()

    if not samples:
        print("尚無 product_ingredients 資料")
    else:
        product_ids = [s['product_id'] for s in samples]
        print(f"測試商品：{[s['product_name'][:30] for s in samples]}\n")

        # 測試 1：敏感肌
        print("=== 測試 1：敏感肌 ===")
        result = graph_search(product_ids, user_skin_type='sensitive')
        print(f"成分：{[i['ingredient_name_zh'] for i in result['ingredients']]}")
        print(f"適合訴求：{result['product_suits'][:1]}")
        print(f"警告：{result['warnings']}")
        print(f"風險規則：{[r['description'] for r in result['risk_warns']]}")
        print(f"\n格式化輸出：\n{format_graph_result(result)}")

        # 測試 2：乾性肌
        print("\n=== 測試 2：乾性肌 ===")
        result2 = graph_search(product_ids, user_skin_type='dry')
        print(f"警告：{result2['warnings']}")
        print(f"\n格式化輸出：\n{format_graph_result(result2)}")