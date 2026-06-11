from pymongo import MongoClient

uri = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"
client = MongoClient(uri)
col = client['cosmetic_rag']['products']

products = list(col.find(
    {'exclude': False},
    {'name': 1, 'brand': 1, 'category': 1, 'brief': 1, 'price': 1}
))

# 分類
original = [p for p in products if any(
    c in p.get('brief', '') for c in ['●', '☑', '★', '◆', '▲', '•', '˙']
)]
ai_generated = [p for p in products if p.get('brief') and not any(
    c in p.get('brief', '') for c in ['●', '☑', '★', '◆', '▲', '•', '˙']
)]

print(f"總計：{len(products)} 筆")
print(f"原始 brief：{len(original)} 筆")
print(f"AI 生成（需補齊）：{len(ai_generated)} 筆")

print("\n" + "="*80)
print("【原始 brief - 41筆】")
print("="*80)
for i, p in enumerate(original):
    print(f"\n[{i+1}] {p['name']}")
    print(f"品牌：{p.get('brand','')} | 品類：{p['category']} | 售價：NT${p.get('price',0)}")
    print(f"簡介：{p.get('brief','')[:200]}")

print("\n" + "="*80)
print("【AI 生成 brief - 55筆（需爬蟲補齊）】")
print("="*80)
for i, p in enumerate(ai_generated):
    print(f"\n[{i+1}] {p['name']}")
    print(f"品牌：{p.get('brand','')} | 品類：{p['category']} | 售價：NT${p.get('price',0)}")
    print(f"目前簡介：{p.get('brief','')[:200]}")

client.close()