"""
商品分析 Agent
負責：
1. 向量搜尋候選商品（product_search）
2. Knowledge Graph 多跳查詢（graph_search）
3. 過濾禁忌成分
4. 商品排序
5. 回傳結構化商品列表
"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from FlagEmbedding import BGEM3FlagModel
from pymongo import MongoClient
from schemas.intent import IntentParseResult
from tools.search.graph_search import graph_search, format_graph_result

MONGO_URI = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"

_model = None

def get_model():
    global _model
    if _model is None:
        _model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)
    return _model


def product_search(query: str, category: str = None, top_k: int = 5) -> list:
    """向量搜尋商品"""
    model = get_model()
    vec = model.encode([query])['dense_vecs'][0].tolist()

    filter_dict = {"exclude": False}
    if category and category != "不明":
        filter_dict["category"] = category

    pipeline = [
        {
            "$vectorSearch": {
                "index": "product_vector_index",
                "path": "embedding",
                "queryVector": vec,
                "numCandidates": 50,
                "limit": top_k,
                "filter": filter_dict,
            }
        },
        {
            "$project": {
                "name": 1, "brand": 1, "category": 1,
                "price": 1, "brief": 1,
                "score": {"$meta": "vectorSearchScore"},
            }
        }
    ]

    client = MongoClient(MONGO_URI)
    results = list(client['cosmetic_rag']['products'].aggregate(pipeline))
    client.close()
    return results


def run(intent: IntentParseResult, disliked_ingredients: list = None) -> dict:
    """
    商品分析 Agent 主流程
    1. 向量搜尋
    2. Graph 多跳查詢
    3. 過濾禁忌成分
    4. 排序
    5. 回傳結果
    """
    disliked_ingredients = disliked_ingredients or []

    # Step 1：向量搜尋
    query = ' '.join(intent.query_expansion) if intent.query_expansion else intent.raw_query
    category = intent.product_category.value if intent.product_category.value != "不明" else None
    skin_type = intent.skin_type.value if intent.skin_type.value != "unknown" else None

    candidates = product_search(query, category=category, top_k=8)

    if not candidates:
        return {
            "products": [],
            "graph_result": {},
            "warnings": [],
            "message": "找不到符合條件的商品",
        }

    product_ids = [str(p['_id']) for p in candidates]

    # Step 2：Graph 多跳查詢
    graph_result = graph_search(product_ids, user_skin_type=skin_type)

    # Step 3：過濾禁忌成分
    if disliked_ingredients:
        filtered_ids = set()
        for pi in graph_result.get('ingredients', []):
            ing_name = pi.get('ingredient_name_zh', '')
            ing_en = pi.get('ingredient_name_en', '').lower()
            for disliked in disliked_ingredients:
                if disliked in ing_name or disliked.lower() in ing_en:
                    product_id = pi.get('product_id', '')
                    if product_id:
                        filtered_ids.add(product_id)

        candidates = [p for p in candidates if str(p['_id']) not in filtered_ids]

    # Step 4：排序（有警告的商品往後排）
    warned_ids = set()
    for w in graph_result.get('warnings', []):
        for p in candidates:
            if str(p['_id']) in product_ids:
                warned_ids.add(str(p['_id']))

    candidates.sort(key=lambda p: (
        1 if str(p['_id']) in warned_ids else 0,
        -p.get('score', 0)
    ))

    # Step 5：整理輸出
    output_products = []
    for p in candidates[:5]:
        output_products.append({
            'id': str(p['_id']),
            'name': p.get('name', ''),
            'brand': p.get('brand', ''),
            'category': p.get('category', ''),
            'price': p.get('price', 0),
            'brief': p.get('brief', '')[:150],
            'score': round(p.get('score', 0), 3),
        })

    return {
        "products": output_products,
        "graph_summary": format_graph_result(graph_result),
        "warnings": graph_result.get('warnings', []),
        "total_candidates": len(candidates),
    }


if __name__ == '__main__':
    from schemas.intent import IntentParseResult, IntentType, SkinType, ProductCategory, TexturePreference

    print("=== 測試 1：乾肌找保濕面膜 ===")
    intent1 = IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.DRY,
        concern=['保濕'],
        product_category=ProductCategory.MASK,
        texture_preference=TexturePreference.UNKNOWN,
        query_expansion=['保濕', '補水', '鎖水', '乾燥', '面膜'],
        raw_query='乾肌找保濕面膜',
        ambiguity_score=0.1,
    )
    result1 = run(intent1)
    print(f"找到 {len(result1['products'])} 筆商品")
    for p in result1['products']:
        print(f"  [{p['score']}] {p['name']} | NT${p['price']}")
    print(f"Graph 分析：\n{result1['graph_summary']}")
    print(f"警告：{result1['warnings']}")

    print("\n=== 測試 2：敏感肌找精華液（有禁忌成分）===")
    intent2 = IntentParseResult(
        intent_type=IntentType.FIND_PRODUCT,
        skin_type=SkinType.SENSITIVE,
        concern=['舒敏', '保濕'],
        product_category=ProductCategory.SERUM,
        texture_preference=TexturePreference.UNKNOWN,
        query_expansion=['敏感肌', '舒緩', '低刺激', '精華液'],
        raw_query='敏感肌找舒緩精華液',
        ambiguity_score=0.1,
    )
    result2 = run(intent2, disliked_ingredients=['維他命C'])
    print(f"找到 {len(result2['products'])} 筆商品（已過濾維他命C）")
    for p in result2['products']:
        print(f"  [{p['score']}] {p['name']} | NT${p['price']}")
    print(f"警告：{result2['warnings']}")

    print("\n=== 測試 3：油性肌抗痘洗面乳 ===")
    intent3 = IntentParseResult(
        intent_type=IntentType.SYMPTOM_SOLVING,
        skin_type=SkinType.OILY,
        concern=['抗痘', '控油'],
        product_category=ProductCategory.CLEANSER,
        texture_preference=TexturePreference.UNKNOWN,
        query_expansion=['痘痘', '粉刺', '控油', '出油', '洗面乳'],
        raw_query='油性肌抗痘洗面乳',
        ambiguity_score=0.05,
    )
    result3 = run(intent3)
    print(f"找到 {len(result3['products'])} 筆商品")
    for p in result3['products']:
        print(f"  [{p['score']}] {p['name']} | NT${p['price']}")