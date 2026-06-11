"""
Knowledge Graph RAG 完整測試
邊1: PRODUCT ──CONTAINS──→ INGREDIENT
邊2: INGREDIENT ──HAS_RISK──→ RISK_RULE  
邊3: RISK_RULE ──WARNS──→ SKIN_CONCERN
邊4: PRODUCT ──SUITS──→ SKIN_CONCERN
邊5: INGREDIENT ──SUITABLE_FOR──→ SKIN_CONCERN
邊6: REGULATION ──REGULATES──→ PRODUCT
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from pymongo import MongoClient
from tools.search.graph_search import graph_search, format_graph_result

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"

client = MongoClient(MONGO_URI)
db = client['cosmetic_rag']

samples = list(db['product_ingredients'].find(
    {'match_count': {'$gt': 0}},
    {'product_id': 1, 'product_name': 1}
).limit(3))
client.close()

product_ids = [s['product_id'] for s in samples]
product_names = [s['product_name'] for s in samples]

print("=" * 60)
print("Knowledge Graph RAG 完整測試")
print("=" * 60)
for i, n in enumerate(product_names):
    print(f"  {i+1}. {n}")

# ── 邊5：INGREDIENT → SKIN_CONCERN ──
print("\n" + "=" * 60)
print("邊5：INGREDIENT ──SUITABLE_FOR──→ SKIN_CONCERN")
print("=" * 60)
client = MongoClient(MONGO_URI)
db = client['cosmetic_rag']
ings = list(db['ingredients'].find(
    {'suitable_for_concerns': {'$exists': True}},
    {'ingredient_name_zh': 1, 'suitable_for': 1, 'suitable_for_concerns': 1}
).limit(3))
for ing in ings:
    print(f"  {ing['ingredient_name_zh']}")
    print(f"    suitable_for: {ing['suitable_for']}")
    print(f"    → concern_ids: {ing['suitable_for_concerns']}")
client.close()

# ── 邊6：REGULATION → PRODUCT ──
print("\n" + "=" * 60)
print("邊6：REGULATION ──REGULATES──→ PRODUCT")
print("=" * 60)
client = MongoClient(MONGO_URI)
db = client['cosmetic_rag']

# banned_claim 範例
banned = list(db['regulations'].find(
    {'type': 'banned_claim', 'regulates_categories': {'$exists': True}},
    {'text': 1, 'type': 1, 'regulates_categories': 1, 'regulates_product_count': 1}
).limit(2))
print("  禁用宣稱：")
for r in banned:
    print(f"    [{r['type']}] {r['text'][:50]}")
    print(f"      → 規範品類: {r['regulates_categories'][:3]}")
    print(f"      → 規範商品數: {r['regulates_product_count']}")

# allowed_claim 範例
allowed = list(db['regulations'].find(
    {'type': 'allowed_claim', 'regulates_categories': {'$exists': True}},
    {'text': 1, 'type': 1, 'regulates_categories': 1}
).limit(2))
print("  允許宣稱：")
for r in allowed:
    print(f"    [{r['type']}] {r['text'][:50]}")
    print(f"      → 規範品類: {r['regulates_categories'][:3]}")

# 特定品類的法規數量
for cat in ['防曬乳', '精華液', '洗面乳']:
    count = db['regulations'].count_documents({'regulates_categories': cat})
    print(f"  規範「{cat}」的法規：{count} 條")
client.close()

# ── Multi-hop 完整查詢 ──
print("\n" + "=" * 60)
print("Multi-hop 完整查詢（三種膚質）")
print("=" * 60)

for skin_type in ['sensitive', 'dry', 'oily']:
    print(f"\n--- 膚質：{skin_type} ---")
    result = graph_search(product_ids, user_skin_type=skin_type)
    print(format_graph_result(result))