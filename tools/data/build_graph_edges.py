"""
建立 Knowledge Graph 邊
1. RISK_RULE ──WARNS──→ SKIN_CONCERN
2. PRODUCT ──SUITS──→ SKIN_CONCERN
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from pymongo import MongoClient, UpdateOne

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"

# risk_rules condition value → skin_concerns _id 對應表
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

# intent concern → skin_concerns _id 對應表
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


def build_risk_warns_concern(db):
    """RISK_RULE ──WARNS──→ SKIN_CONCERN"""
    print("\n=== 建立 RISK_RULE → SKIN_CONCERN 邊 ===")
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
    print(f"  更新 {count} 筆 risk_rules，加入 warns_skin_concerns 欄位")


def build_product_suits_concern(db):
    """PRODUCT ──SUITS──→ SKIN_CONCERN"""
    print("\n=== 建立 PRODUCT → SKIN_CONCERN 邊 ===")
    ops = []
    count = 0

    # 讀取 product_ingredients 找已知成分
    pi_map = {}
    for pi in db['product_ingredients'].find({}):
        pi_map[pi['product_id']] = pi.get('matched_ingredients', [])

    for product in db['products'].find({'exclude': False}, {'embedding': 0}):
        pid = str(product['_id'])
        suits = set()

        # 從 category 推斷
        cat = product.get('category', '')
        if cat in ['洗面乳']:
            suits.update(['concern_acne', 'concern_seborrhoea', 'concern_clogged_pores'])
        elif cat in ['化妝水']:
            suits.update(['concern_dry_skin', 'concern_dehydrated_skin'])
        elif cat in ['面膜']:
            suits.update(['concern_dry_skin', 'concern_dehydrated_skin', 'concern_sensitive_skin'])
        elif cat in ['精華液']:
            suits.update(['concern_wrinkles', 'concern_melasma', 'concern_acne'])
        elif cat in ['乳液']:
            suits.update(['concern_dry_skin', 'concern_barrier_disruption'])
        elif cat in ['防曬乳']:
            suits.update(['concern_photosensitivity', 'concern_solar_lentigo'])
        elif cat in ['保濕棉片']:
            suits.update(['concern_dry_skin', 'concern_dehydrated_skin'])

        # 從 brief 的 concern 關鍵字推斷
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
    print(f"  更新 {count} 筆 products，加入 suits_skin_concerns 欄位")


if __name__ == '__main__':
    client = MongoClient(MONGO_URI)
    db = client['cosmetic_rag']

    build_risk_warns_concern(db)
    build_product_suits_concern(db)

    # 驗證
    print("\n=== 驗證 ===")
    sample_risk = db['risk_rules'].find_one(
        {'warns_skin_concerns': {'$exists': True}},
        {'_id': 1, 'description': 1, 'warns_skin_concerns': 1}
    )
    if sample_risk:
        print(f"risk_rule 範例：{sample_risk['description']}")
        print(f"  warns → {sample_risk['warns_skin_concerns']}")

    sample_product = db['products'].find_one(
        {'suits_skin_concerns': {'$exists': True}, 'exclude': False},
        {'name': 1, 'category': 1, 'suits_skin_concerns': 1}
    )
    if sample_product:
        print(f"\nproduct 範例：{sample_product['name']}")
        print(f"  suits → {sample_product['suits_skin_concerns']}")

    client.close()