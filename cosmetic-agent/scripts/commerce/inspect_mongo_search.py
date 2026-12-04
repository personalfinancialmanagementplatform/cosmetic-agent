"""Manual legacy data maintenance; never run as an automated test."""


def main():
    import os

    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise SystemExit("MONGODB_URI is required; no connection or model was started.")
    if not uri.startswith(("mongodb://", "mongodb+srv://")):
        raise SystemExit("MONGODB_URI must use mongodb:// or mongodb+srv://.")

    from FlagEmbedding import BGEM3FlagModel
    from pymongo import MongoClient

    model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=True)
    client = MongoClient(uri)
    col = client["cosmetic_rag"]["products"]

    def search(query, category=None, top_k=5):
        vec = model.encode([query])["dense_vecs"][0].tolist()

        filter_dict = {"exclude": False}
        if category:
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
                    "name": 1,
                    "brand": 1,
                    "category": 1,
                    "price": 1,
                    "brief": 1,
                    "score": {"$meta": "vectorSearchScore"},
                }
            },
        ]
        return list(col.aggregate(pipeline))

    print("=== 查詢：保濕面膜 ===")
    for p in search("保濕面膜"):
        print(f"  [{p['score']:.3f}] {p['name']} | {p['category']} | NT${p['price']}")

    print("\n=== 查詢：油性肌抗痘 ===")
    for p in search("油性肌抗痘控油"):
        print(f"  [{p['score']:.3f}] {p['name']} | {p['category']} | NT${p['price']}")

    print("\n=== 查詢：抗老緊緻（只找精華液）===")
    for p in search("抗老緊緻逆齡", category="精華液"):
        print(f"  [{p['score']:.3f}] {p['name']} | {p['category']} | NT${p['price']}")

    print("\n=== 查詢：敏感肌舒緩 ===")
    for p in search("敏感肌舒緩低刺激"):
        print(f"  [{p['score']:.3f}] {p['name']} | {p['category']} | NT${p['price']}")

    print("\n=== 查詢：美白淡斑（只找化妝水）===")
    for p in search("美白淡斑透亮", category="化妝水"):
        print(f"  [{p['score']:.3f}] {p['name']} | {p['category']} | NT${p['price']}")

    client.close()


if __name__ == "__main__":
    main()
