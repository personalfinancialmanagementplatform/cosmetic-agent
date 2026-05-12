"""
建立 product_ingredients 關聯表
用 TAIDE 從 products.brief 抽取成分名稱
對應到 ingredients collection
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

import json
import time
from litellm import completion
from pymongo import MongoClient, UpdateOne
from dotenv import load_dotenv
import os

load_dotenv()

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"

SYSTEM_PROMPT = """你是化妝品成分分析專家。
從以下商品描述中，抽取出所有明確提到的成分名稱。
只輸出純 JSON 陣列，不要任何說明：
["成分1", "成分2", "成分3"]
如果沒有明確成分，輸出空陣列：[]"""


def extract_ingredients_from_brief(name: str, brief: str) -> list[str]:
    if not brief:
        return []
    try:
        resp = completion(
            model="openai/taide-12b",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"商品：{name}\n描述：{brief}"}
            ],
            api_base=os.getenv("TAIDE_BASE_URL", "http://localhost:8000/v1"),
            api_key="dummy",
            max_tokens=200,
            temperature=0.0,
        )
        raw = resp.choices[0].message.content.strip()
        # 清理並解析 JSON
        start = raw.find("[")
        end = raw.rfind("]") + 1
        if start != -1 and end > start:
            return json.loads(raw[start:end])
    except Exception as e:
        print(f"  抽取失敗：{e}")
    return []


def match_to_ingredients_db(extracted: list[str], all_ingredients: list) -> list[dict]:
    """
    將抽取到的成分名稱對應到 ingredients collection
    模糊匹配：ingredient_name_zh 或 ingredient_name_en 或 aliases
    """
    matched = []
    for name in extracted:
        name_lower = name.lower()
        for ing in all_ingredients:
            zh = ing.get('ingredient_name_zh', '').lower()
            en = ing.get('ingredient_name_en', '').lower()
            aliases = [a.lower() for a in ing.get('aliases', [])]
            aliases_zh = [a.lower() for a in ing.get('aliases_normalized', [])]

            if (name_lower in zh or zh in name_lower or
                name_lower in en or en in name_lower or
                any(name_lower in a or a in name_lower for a in aliases + aliases_zh)):
                matched.append({
                    'ingredient_id': str(ing['_id']),
                    'ingredient_name_zh': ing.get('ingredient_name_zh', ''),
                    'ingredient_name_en': ing.get('ingredient_name_en', ''),
                })
                break
    return matched


if __name__ == '__main__':
    client = MongoClient(MONGO_URI)
    db = client['cosmetic_rag']

    # 讀取所有成分
    all_ingredients = list(db['ingredients'].find({}))
    print(f"成分資料庫：{len(all_ingredients)} 筆")

    # 讀取所有保養品
    products = list(db['products'].find(
        {'exclude': False},
        {'_id': 1, 'name': 1, 'brief': 1, 'category': 1}
    ))
    print(f"商品：{len(products)} 筆\n")

    ops = []
    for i, p in enumerate(products):
        name = p.get('name', '')
        brief = p.get('brief', '')

        print(f"[{i+1}/{len(products)}] {name[:40]}")

        # 抽取成分
        extracted = extract_ingredients_from_brief(name, brief)
        print(f"  抽取：{extracted}")

        # 對應到 ingredients DB
        matched = match_to_ingredients_db(extracted, all_ingredients)
        print(f"  匹配：{[m['ingredient_name_zh'] for m in matched]}")

        doc = {
            '_id': f"pi_{p['_id']}",
            'product_id': str(p['_id']),
            'product_name': name,
            'extracted_ingredients': extracted,      # TAIDE 抽出的原始文字
            'matched_ingredients': matched,          # 對應到 DB 的結構化資料
            'match_count': len(matched),
        }
        ops.append(UpdateOne({'_id': doc['_id']}, {'$set': doc}, upsert=True))
        time.sleep(0.3)

    # 寫入 product_ingredients collection
    if ops:
        result = db['product_ingredients'].bulk_write(ops)
        print(f"\n✅ 寫入完成：{result.upserted_count} 筆")

    # 統計
    total = db['product_ingredients'].count_documents({})
    has_match = db['product_ingredients'].count_documents({'match_count': {'$gt': 0}})
    print(f"總筆數：{total}，有匹配成分：{has_match} 筆")
    client.close()