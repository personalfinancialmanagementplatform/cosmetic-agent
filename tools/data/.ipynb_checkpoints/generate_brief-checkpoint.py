"""
用 TAIDE 為沒有 brief 的商品生成含成分資訊的產品描述
生成後重新 embed 存回 MongoDB
"""
import time
from litellm import completion
from pymongo import MongoClient, UpdateOne
from FlagEmbedding import BGEM3FlagModel

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"

SYSTEM_PROMPT = """你是台灣藥妝電商的產品文案專員。
根據商品名稱和品類，生成2-3句繁體中文產品描述。
描述必須包含：
1. 主要功效成分（明確列出1-3個成分名稱）
2. 適合膚質
3. 使用感受或效果

格式範例：
「蘊含玻尿酸與神經醯胺，深層補水鎖濕，強化肌膚屏障。適合乾性及敏感肌使用，質地水潤不黏膩，長效保濕一整天。」

直接輸出描述文字，不要加任何前綴或編號。
不得宣稱醫療效能，使用合法化妝品宣稱詞句。"""


def generate_brief(name: str, category: str) -> str:
    prompt = f"商品名稱：{name}\n品類：{category}\n請生成產品描述："
    try:
        resp = completion(
            model="openai/taide-12b",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ],
            api_base="http://localhost:8000/v1",
            api_key="dummy",
            max_tokens=150,
            temperature=0.7,
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"  生成失敗：{e}")
        return ""


client = MongoClient(MONGO_URI)
col = client['cosmetic_rag']['products']

# 取沒有 brief 的商品
products = list(col.find(
    {'exclude': False, '$or': [{'brief': ''}, {'brief': None}]},
    {'_id': 1, 'name': 1, 'category': 1, 'brand': 1, 'slogan': 1}
))
print(f"需要生成 brief 的商品：{len(products)} 筆\n")

# Step 1：生成 brief
results = []
for i, p in enumerate(products):
    print(f"[{i+1}/{len(products)}] {p['name']}")
    brief = generate_brief(p['name'], p['category'])
    print(f"  → {brief[:80]}...")
    results.append({'_id': p['_id'], 'name': p['name'], 'category': p['category'],
                    'brand': p.get('brand', ''), 'slogan': p.get('slogan', ''), 'brief': brief})
    time.sleep(0.3)

print(f"\n生成完成，共 {len(results)} 筆")

# Step 2：重新 embed（name + category + brand + slogan + brief）
print("\n載入 BGE-M3...")
model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)

texts = []
for r in results:
    parts = [r['name'], r['category'], r['brand'], r['slogan'], r['brief']]
    texts.append(' '.join(x for x in parts if x))

print(f"開始 embedding {len(texts)} 筆...")
embeddings = model.encode(texts, batch_size=32)['dense_vecs']
print("embedding 完成")

# Step 3：存回 MongoDB
ops = []
for i, r in enumerate(results):
    ops.append(UpdateOne(
        {'_id': r['_id']},
        {'$set': {
            'brief': r['brief'],
            'embedding': embeddings[i].tolist()
        }}
    ))

result = col.bulk_write(ops)
print(f"\n✅ 更新完成：{result.modified_count} 筆")
print(f"現在有 brief 的商品：{col.count_documents({'exclude': False, 'brief': {'$ne': ''}})}")
client.close()