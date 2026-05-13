"""
建立 Knowledge Graph 邊
1. RISK_RULE ──WARNS──→ SKIN_CONCERN
2. PRODUCT ──SUITS──→ SKIN_CONCERN
3. INGREDIENT ──SUITABLE_FOR──→ SKIN_CONCERN
6. REGULATION ──REGULATES──→ PRODUCT
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

import time
import os
from pymongo import MongoClient, UpdateOne
from litellm import completion
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"

CONDITION_TO_CONCERN = {
    'sensitive_skin':          'concern_sensitive_skin',
    'very_sensitive_skin':     'concern_sensitive_skin',
    'very_sensitive_skin_initial_phase': 'concern_sensitive_skin',
    'dry_skin':                'concern_dry_skin',
    'very_dry_skin':           'concern_dry_skin',
    'oily_skin':               'concern_seborrhoea',
    'very_oily_skin':          'concern_seborrhoea',
    'acne_prone_skin':         'concern_acne',
    'acne':                    'concern_acne',
    'rosacea':                 'concern_rosacea',
    'allergy_prone_skin':      'concern_allergic_contact_dermatitis',
    'irritated_skin':          'concern_irritant_contact_dermatitis',
    'impaired_skin_barrier':   'concern_barrier_disruption',
    'damaged_skin':            'concern_barrier_disruption',
    'daytime':                 'concern_photosensitivity',
    'pregnancy':               None,
    'children':                None,
    'first_time_use':          None,
    'overuse':                 None,
    'fish_allergy':            None,
    'soy_allergy':             None,
    'oat_allergy':             None,
    'ragweed_allergy':         None,
    'camellia_allergy':        None,
    'licorice_allergy':        None,
    'grain_sensitivity':       None,
    'plant_oil_sensitivity':   None,
    'plant_extract_sensitivity': None,
    'retinoid_intolerance':    'concern_sensitive_skin',
    'glutathione_sensitivity': None,
    'sea_buckthorn_allergy':   None,
    'salmon_derived_ingredient_sensitivity': None,
    'bovine_derived_ingredient_sensitivity': None,
    'sensitivity_to_soybean_derived_ingredients': None,
    'asteraceae_family_allergy': None,
}

INTENT_CONCERN_TO_SKIN = {
    '保濕':   ['concern_dry_skin', 'concern_dehydrated_skin'],
    '抗皺':   ['concern_wrinkles'],
    '緊緻':   ['concern_sagging_skin'],
    '亮白':   ['concern_melasma', 'concern_freckles', 'concern_solar_lentigo'],
    '透亮':   ['concern_postinflammatory_hyperpigmentation'],
    '逆齡':   ['concern_wrinkles', 'concern_sagging_skin'],
    '舒緩':   ['concern_sensitive_skin', 'concern_rosacea'],
    '舒敏':   ['concern_sensitive_skin', 'concern_atopic_dermatitis'],
    '抗痘':   ['concern_acne', 'concern_comedonal_acne', 'concern_inflammatory_acne'],
    '控油':   ['concern_seborrhoea', 'concern_enlarged_pores'],
    '毛孔':   ['concern_enlarged_pores', 'concern_clogged_pores'],
    '美白':   ['concern_melasma', 'concern_freckles', 'concern_solar_lentigo'],
    '淡斑':   ['concern_melasma', 'concern_postinflammatory_hyperpigmentation'],
}

SUITABLE_FOR_TO_CONCERN = {
    'aging_skin':           'concern_wrinkles',
    'hyperpigmentation':    'concern_melasma',
    'dull_skin':            'concern_postinflammatory_hyperpigmentation',
    'dry_skin':             'concern_dry_skin',
    'dehydrated_skin':      'concern_dehydrated_skin',
    'oily_skin':            'concern_seborrhoea',
    'acne_prone_skin':      'concern_acne',
    'sensitive_skin':       'concern_sensitive_skin',
    'rosacea':              'concern_rosacea',
    'enlarged_pores':       'concern_enlarged_pores',
    'clogged_pores':        'concern_clogged_pores',
    'barrier_damage':       'concern_barrier_disruption',
    'uneven_skin_tone':     'concern_melasma',
    'fine_lines':           'concern_wrinkles',
    'sagging_skin':         'concern_sagging_skin',
    'dark_spots':           'concern_solar_lentigo',
    'sun_damage':           'concern_sunburn',
    'irritated_skin':       'concern_irritant_contact_dermatitis',
    'normal_skin':          None,
    'all_skin_types':       None,
}

# 法規 type → 適用商品品類
REGULATION_CATEGORY_MAP = {
    'banned_claim':   ['面膜', '精華液', '乳液', '化妝水', '洗面乳', '防曬乳', '保濕棉片'],
    'allowed_claim':  ['面膜', '精華液', '乳液', '化妝水', '洗面乳', '防曬乳', '保濕棉片'],
    'faq':            [],
    'article':        ['面膜', '精華液', '乳液', '化妝水', '洗面乳', '防曬乳', '保濕棉片'],
    'guideline':      [],
}

# 法規關鍵字 → 特定品類
REGULATION_KEYWORD_CATEGORY = {
    '防曬':   ['防曬乳'],
    'SPF':    ['防曬乳'],
    'PA':     ['防曬乳'],
    '洗面':   ['洗面乳'],
    '洗顏':   ['洗面乳'],
    '面膜':   ['面膜'],
    '精華':   ['精華液'],
    '化妝水': ['化妝水'],
    '乳液':   ['乳液'],
    '乳霜':   ['乳液'],
    '棉片':   ['保濕棉片'],
    '美白':   ['精華液', '化妝水', '面膜'],
    '保濕':   ['面膜', '精華液', '乳液', '化妝水'],
    '抗老':   ['精華液', '乳液', '面膜'],
    '抗皺':   ['精華液', '乳液'],
    '除皺':   ['精華液', '乳液'],
    '痘':     ['洗面乳', '精華液'],
    '控油':   ['洗面乳', '化妝水'],
}


def build_risk_warns_concern(db):
    """RISK_RULE ──WARNS──→ SKIN_CONCERN"""
    print("\n=== 邊1：RISK_RULE → SKIN_CONCERN ===")
    ops = []
    count = 0

    for rule in db['risk_rules'].find({}, {'embedding': 0}):
        warned_concerns = []
        for cond in rule.get('conditions', []):
            val = cond.get('value', '')
            concern_id = CONDITION_TO_CONCERN.get(val)
            if concern_id and concern_id not in warned_concerns:
                warned_concerns.append(concern_id)

        if warned_concerns:
            ops.append(UpdateOne(
                {'_id': rule['_id']},
                {'$set': {'warns_skin_concerns': warned_concerns}},
            ))
            count += 1

    if ops:
        db['risk_rules'].bulk_write(ops)
    print(f"  更新 {count} 筆 risk_rules")


def build_product_suits_concern(db):
    """PRODUCT ──SUITS──→ SKIN_CONCERN"""
    print("\n=== 邊2：PRODUCT → SKIN_CONCERN ===")
    ops = []
    count = 0

    for product in db['products'].find({'exclude': False}, {'embedding': 0}):
        suits = set()
        cat = product.get('category', '')

        if cat == '洗面乳':
            suits.update(['concern_acne', 'concern_seborrhoea', 'concern_clogged_pores'])
        elif cat == '化妝水':
            suits.update(['concern_dry_skin', 'concern_dehydrated_skin'])
        elif cat == '面膜':
            suits.update(['concern_dry_skin', 'concern_dehydrated_skin', 'concern_sensitive_skin'])
        elif cat == '精華液':
            suits.update(['concern_wrinkles', 'concern_melasma', 'concern_acne'])
        elif cat == '乳液':
            suits.update(['concern_dry_skin', 'concern_barrier_disruption'])
        elif cat == '防曬乳':
            suits.update(['concern_photosensitivity', 'concern_solar_lentigo'])
        elif cat == '保濕棉片':
            suits.update(['concern_dry_skin', 'concern_dehydrated_skin'])

        brief = product.get('brief', '') + product.get('slogan', '')
        for concern_key, concern_ids in INTENT_CONCERN_TO_SKIN.items():
            if concern_key in brief:
                suits.update(concern_ids)

        if suits:
            ops.append(UpdateOne(
                {'_id': product['_id']},
                {'$set': {'suits_skin_concerns': list(suits)}},
            ))
            count += 1

    if ops:
        db['products'].bulk_write(ops)
    print(f"  更新 {count} 筆 products")


def build_ingredient_suitable_for_concern(db):
    """INGREDIENT ──SUITABLE_FOR──→ SKIN_CONCERN"""
    print("\n=== 邊3：INGREDIENT → SKIN_CONCERN ===")
    ops = []
    count = 0

    for ing in db['ingredients'].find({}, {'embedding': 0}):
        suitable_for = ing.get('suitable_for', [])
        concern_ids = []

        for sf in suitable_for:
            concern_id = SUITABLE_FOR_TO_CONCERN.get(sf)
            if concern_id and concern_id not in concern_ids:
                concern_ids.append(concern_id)

        if concern_ids:
            ops.append(UpdateOne(
                {'_id': ing['_id']},
                {'$set': {'suitable_for_concerns': concern_ids}},
            ))
            count += 1

    if ops:
        db['ingredients'].bulk_write(ops)
    print(f"  更新 {count} 筆 ingredients")

    sample = db['ingredients'].find_one(
        {'suitable_for_concerns': {'$exists': True}},
        {'ingredient_name_zh': 1, 'suitable_for': 1, 'suitable_for_concerns': 1}
    )
    if sample:
        print(f"  範例：{sample['ingredient_name_zh']}")
        print(f"    suitable_for: {sample['suitable_for']}")
        print(f"    → concern_ids: {sample['suitable_for_concerns']}")


def build_regulation_regulates_product(db):
    """REGULATION ──REGULATES──→ PRODUCT"""
    print("\n=== 邊6：REGULATION → PRODUCT ===")
    ops = []
    count = 0

    for reg in db['regulations'].find({}, {'embedding': 0}):
        reg_type = reg.get('type', '')
        text = reg.get('text', '')

        # 從 type 取基本適用品類
        base_categories = REGULATION_CATEGORY_MAP.get(reg_type, [])

        # 從關鍵字細化適用品類
        specific_categories = set()
        for keyword, categories in REGULATION_KEYWORD_CATEGORY.items():
            if keyword in text:
                specific_categories.update(categories)

        # 最終適用品類：有關鍵字就用關鍵字，沒有就用 type 的預設
        final_categories = list(specific_categories) if specific_categories else base_categories

        if not final_categories:
            continue

        # 找對應的 product _id
        product_ids = [
            str(p['_id'])
            for p in db['products'].find(
                {'category': {'$in': final_categories}, 'exclude': False},
                {'_id': 1}
            )
        ]

        if product_ids:
            ops.append(UpdateOne(
                {'_id': reg['_id']},
                {'$set': {
                    'regulates_categories': final_categories,
                    'regulates_product_count': len(product_ids),
                }},
            ))
            count += 1

    if ops:
        db['regulations'].bulk_write(ops)
    print(f"  更新 {count} 筆 regulations")

    sample = db['regulations'].find_one(
        {'regulates_categories': {'$exists': True}},
        {'text': 1, 'type': 1, 'regulates_categories': 1, 'regulates_product_count': 1}
    )
    if sample:
        print(f"  範例：{sample['text'][:60]}")
        print(f"    type: {sample['type']}")
        print(f"    → 適用品類: {sample['regulates_categories']}")
        print(f"    → 適用商品數: {sample['regulates_product_count']}")


if __name__ == '__main__':
    client = MongoClient(MONGO_URI)
    db = client['cosmetic_rag']

    build_risk_warns_concern(db)
    build_product_suits_concern(db)
    build_ingredient_suitable_for_concern(db)
    build_regulation_regulates_product(db)

    print("\n=== 最終驗證 ===")
    print(f"risk_rules 有 warns_skin_concerns：{db['risk_rules'].count_documents({'warns_skin_concerns': {'$exists': True}})}")
    print(f"products 有 suits_skin_concerns：{db['products'].count_documents({'suits_skin_concerns': {'$exists': True}})}")
    print(f"ingredients 有 suitable_for_concerns：{db['ingredients'].count_documents({'suitable_for_concerns': {'$exists': True}})}")
    print(f"regulations 有 regulates_categories：{db['regulations'].count_documents({'regulates_categories': {'$exists': True}})}")

    client.close()