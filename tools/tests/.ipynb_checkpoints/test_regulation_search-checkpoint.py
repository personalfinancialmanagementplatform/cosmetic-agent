from FlagEmbedding import BGEM3FlagModel
from pymongo import MongoClient

model = BGEM3FlagModel('BAAI/bge-m3', use_fp16=True)
uri = "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/cosmetic_rag?appName=Cluster0"
client = MongoClient(uri)
col = client['cosmetic_rag']['regulations']


def search_regulation(query, reg_type=None, top_k=5):
    vec = model.encode([query])['dense_vecs'][0].tolist()

    filter_dict = {}
    if reg_type:
        filter_dict["type"] = reg_type

    pipeline = [
        {
            "$vectorSearch": {
                "index": "regulation_vector_index",
                "path": "embedding",
                "queryVector": vec,
                "numCandidates": 100,
                "limit": top_k,
                "filter": filter_dict if filter_dict else {}
            }
        },
        {
            "$project": {
                "law_name": 1, "article": 1, "text": 1, "type": 1,
                "score": {"$meta": "vectorSearchScore"}
            }
        }
    ]
    return list(col.aggregate(pipeline))


print("=== 查詢：除皺 是否違規 ===")
for r in search_regulation("除皺", reg_type="banned_claim"):
    print(f"  [{r['score']:.3f}] {r['text'][:80]}")

print("\n=== 查詢：消炎殺菌 ===")
for r in search_regulation("消炎殺菌抗菌"):
    print(f"  [{r['score']:.3f}] [{r['type']}] {r['text'][:80]}")

print("\n=== 查詢：敏感肌可以宣稱什麼 ===")
for r in search_regulation("敏感肌 宣稱", reg_type="allowed_claim"):
    print(f"  [{r['score']:.3f}] {r['text'][:80]}")

print("\n=== 查詢：保濕宣稱是否合法 ===")
for r in search_regulation("保濕 宣稱 合法"):
    print(f"  [{r['score']:.3f}] [{r['type']}] {r['text'][:80]}")

print("\n=== 查詢：化妝品廣告規定 ===")
for r in search_regulation("化妝品廣告宣傳規定"):
    print(f"  [{r['score']:.3f}] [{r['type']}] {r['text'][:80]}")

client.close()