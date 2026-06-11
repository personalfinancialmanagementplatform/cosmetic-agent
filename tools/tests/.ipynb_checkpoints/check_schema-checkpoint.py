from pymongo import MongoClient

uri = "REMOVED_EXPOSED_CREDENTIAL"
client = MongoClient(uri)
col = client['cosmetic_rag']['products']

products = list(col.find({'exclude': False}, {'name': 1, 'brief': 1, 'brand': 1, 'category': 1}))
ai_generated = [p for p in products if p.get('brief') and not any(
    c in p.get('brief', '') for c in ['●', '☑', '★', '◆', '▲', '•', '˙']
)]

from collections import Counter
brands = Counter(p.get('brand', '無品牌') for p in ai_generated)
print(f"AI 生成共 {len(ai_generated)} 筆\n")
print("品牌分布：")
for brand, count in brands.most_common():
    print(f"  [{count}] {brand}")

print(f"\n全部 {len(ai_generated)} 筆商品名稱：")
for i, p in enumerate(ai_generated):
    print(f"  [{i+1}] [{p['category']}] {p['name']} | brand: {p.get('brand', '')}")