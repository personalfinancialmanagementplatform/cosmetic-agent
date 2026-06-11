"""
Knowledge Graph RAG 查詢
Multi-hop 查詢，沿著邊跨 collection

已建立的邊：
1. PRODUCT ──CONTAINS──→ INGREDIENT (via product_ingredients)
2. INGREDIENT ──HAS_RISK──→ RISK_RULE
3. RISK_RULE ──WARNS──→ SKIN_CONCERN (warns_skin_concerns)
4. PRODUCT ──SUITS──→ SKIN_CONCERN (suits_skin_concerns)
5. INGREDIENT ──SUITABLE_FOR──→ SKIN_CONCERN (suitable_for_concerns)
6. REGULATION ──REGULATES──→ PRODUCT (regulates_categories)
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from pymongo import MongoClient
from bson import ObjectId

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"

CONCERN_ZH = {
    'concern_sensitive_skin': '敏感肌',
    'concern_dry_skin': '乾燥肌膚',
    'concern_dehydrated_skin': '缺水型肌膚',
    'concern_acne': '痤瘡',
    'concern_seborrhoea': '皮脂分泌過多',
    'concern_rosacea': '酒糟性皮膚炎',
    'concern_wrinkles': '皺紋',
    'concern_sagging_skin': '皮膚鬆弛',
    'concern_melasma': '黃褐斑',
    'concern_freckles': '雀斑',
    'concern_solar_lentigo': '日光性斑',
    'concern_postinflammatory_hyperpigmentation': '炎後色素沉澱',
    'concern_enlarged_pores': '毛孔粗大',
    'concern_clogged_pores': '毛孔堵塞',
    'concern_barrier_disruption': '皮膚屏障受損',
    'concern_photosensitivity': '光敏感',
    'concern_sunburn': '曬傷',
    'concern_atopic_dermatitis': '異位性皮膚炎',
    'concern_irritant_contact_dermatitis': '刺激性接觸性皮膚炎',
    'concern_allergic_contact_dermatitis': '過敏性接觸性皮膚炎',
    'concern_comedonal_acne': '粉刺型痤瘡',
    'concern_inflammatory_acne': '發炎型痤瘡',
}


def graph_search(product_ids: list, user_skin_type: str = None) -> dict:
    client = MongoClient(MONGO_URI)
    db = client['cosmetic_rag']

    result = {
        'products': [],
        'ingredients': [],
        'risks': [],
        'skin_concerns': [],
        'suitable_concerns': [],
        'warnings': [],
        'product_suits': [],
        'risk_warns': [],
        'regulations': [],
    }

    # ── 邊1：PRODUCT → INGREDIENT ──
    pi_docs = list(db['product_ingredients'].find(
        {'product_id': {'$in': product_ids}}
    ))

    ingredient_ids = []
    for pi in pi_docs:
        for m in pi.get('matched_ingredients', []):
            iid = m.get('ingredient_id')
            if iid and iid not in ingredient_ids:
                ingredient_ids.append(iid)
            if m not in result['ingredients']:
                result['ingredients'].append(m)

    # ── 邊4：PRODUCT → SKIN_CONCERN ──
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
                'suits_zh': [CONCERN_ZH.get(c, c) for c in prod['suits_skin_concerns']],
            })

    # ── 邊6：REGULATION → PRODUCT ──
    if product_ids:
        prod_categories = list(set([
            p.get('category', '')
            for p in db['products'].find(
                {'_id': {'$in': product_ids}},
                {'category': 1}
            )
        ]))
        regs = list(db['regulations'].find(
            {
                'regulates_categories': {'$in': prod_categories},
                'type': {'$in': ['banned_claim', 'allowed_claim']}
            },
            {'text': 1, 'type': 1, 'regulates_categories': 1}
        ).limit(5))
        for reg in regs:
            result['regulations'].append({
                'type': reg['type'],
                'text': reg['text'][:80],
                'applies_to': reg.get('regulates_categories', []),
            })

    if not ingredient_ids:
        client.close()
        return result

    # ── 邊2：INGREDIENT → HAS_RISK + 邊5：INGREDIENT → SUITABLE_FOR ──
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

        # 邊2：HAS_RISK
        if risks:
            result['risks'].append({
                'ingredient': ing_name_zh,
                'risks': risks,
                'avoid_for': avoid_for,
            })

        # 邊5：SUITABLE_FOR → SKIN_CONCERN
        suitable_concerns = ing.get('suitable_for_concerns', [])
        if suitable_concerns:
            result['suitable_concerns'].append({
                'ingredient': ing_name_zh,
                'suitable_for_concerns': suitable_concerns,
                'suitable_for_concerns_zh': [CONCERN_ZH.get(c, c) for c in suitable_concerns],
            })

        # 膚質警告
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
                        f"{ing_name_zh} 不建議{user_skin_type}膚質使用"
                    )
                    break

    # ── 邊3：RISK_RULE → SKIN_CONCERN ──
    risk_rules = list(db['risk_rules'].find(
        {
            'ingredient_ids': {'$in': ingredient_ids},
            'risk_level': {'$in': ['medium', 'high']},
        },
        {'embedding': 0}
    ))

    for rule in risk_rules:
        warned = rule.get('warns_skin_concerns', [])
        if warned:
            result['risk_warns'].append({
                'description': rule.get('description', ''),
                'risk_level': rule.get('risk_level', ''),
                'recommendation': rule.get('recommendation', ''),
                'warns_skin_concerns': warned,
                'warns_zh': [CONCERN_ZH.get(c, c) for c in warned],
            })

        if user_skin_type and warned:
            skin_concern_map = {
                'sensitive': 'concern_sensitive_skin',
                'dry': 'concern_dry_skin',
                'oily': 'concern_seborrhoea',
            }
            user_concern = skin_concern_map.get(user_skin_type)
            if user_concern and user_concern in warned:
                msg = f"[風險] {rule.get('description', '')}：{rule.get('recommendation', '')}"
                if msg not in result['warnings']:
                    result['warnings'].append(msg)

    client.close()
    return result


def format_graph_result(result: dict) -> str:
    lines = []

    # 邊1
    if result['ingredients']:
        names = list({i['ingredient_name_zh'] for i in result['ingredients'] if i.get('ingredient_name_zh')})
        lines.append(f"【邊1 含有成分】{' / '.join(names)}")

    # 邊2
    if result['risks']:
        for r in result['risks'][:3]:
            lines.append(f"【邊2 成分風險】{r['ingredient']} → {r['risks']}")

    # 邊3
    if result['risk_warns']:
        for rw in result['risk_warns'][:2]:
            lines.append(f"【邊3 警告膚質】{rw['description']} → {rw['warns_zh']}")

    # 邊4
    if result['product_suits']:
        for ps in result['product_suits']:
            lines.append(f"【邊4 商品適合】{ps['product_name'][:25]} → {ps['suits_zh'][:3]}")

    # 邊5
    if result['suitable_concerns']:
        for sc in result['suitable_concerns'][:3]:
            lines.append(f"【邊5 成分適合】{sc['ingredient']} → {sc['suitable_for_concerns_zh']}")

    # 邊6
    if result['regulations']:
        for reg in result['regulations'][:2]:
            lines.append(f"【邊6 法規規範】[{reg['type']}] {reg['text'][:40]}...")

    # 警告
    if result['warnings']:
        lines.append(f"【警告】{'；'.join(result['warnings'][:3])}")
    else:
        lines.append("【警告】無特殊禁忌")

    return '\n'.join(lines)


if __name__ == '__main__':
    client = MongoClient(MONGO_URI)
    db = client['cosmetic_rag']

    samples = list(db['product_ingredients'].find(
        {'match_count': {'$gt': 0}},
        {'product_id': 1, 'product_name': 1}
    ).limit(3))
    client.close()

    product_ids = [s['product_id'] for s in samples]
    print("=" * 60)
    print("Knowledge Graph 六條邊 Multi-hop 測試")
    print("=" * 60)
    print("測試商品：")
    for s in samples:
        print(f"  - {s['product_name']}")

    for skin_type in ['sensitive', 'dry', 'oily']:
        print(f"\n{'=' * 60}")
        print(f"膚質：{skin_type}")
        print('=' * 60)
        result = graph_search(product_ids, user_skin_type=skin_type)
        print(format_graph_result(result))