"""Manual legacy data maintenance; never run as an automated test."""


def main():
    """
    Cyberbiz 商品匯入 MongoDB
    從 xlsx 匯出檔 → 解析 → 存入 cosmetic_rag.products collection
    """
    import pandas as pd
    import re
    import json
    from bs4 import BeautifulSoup
    from pymongo import MongoClient, UpdateOne
    from dotenv import load_dotenv
    import os

    load_dotenv()

    CATEGORY_MAP = {
        "41501化妝水": "化妝水",
        "40809面膜": "面膜",
        "41503乳液.霜": "乳液",
        "41402洗面乳": "洗面乳",
        "41502精華液": "精華液",
        "40706Neogence": "化妝水",
        "40304潤肌精": "乳液",
        "40309雪肌精": "乳液",
        "40202Allie": "防曬乳",
        "40620韓國保養": "保養",
        "60707臉部保養": "保養",
        "40725寵愛之名": "面膜",
        "40603松山油脂": "化妝水",
    }

    def extract_brand(body_html):
        if not body_html or str(body_html) == "nan":
            return ""
        text = BeautifulSoup(str(body_html), "html.parser").get_text()
        m = re.search(r"品牌名稱[：:]\s*([^\n\r◆●☑\n]+)", text)
        return m.group(1).strip()[:30] if m else ""

    def strip_html(html):
        if not html or str(html) == "nan":
            return ""
        return BeautifulSoup(str(html), "html.parser").get_text(separator=" ").strip()

    def parse_products(xlsx_path: str) -> list:
        df = pd.read_excel(xlsx_path)
        products = []
        seen_ids = set()

        for _, row in df.iterrows():
            product_id = row.iloc[0]
            if str(product_id) == "nan" or product_id in seen_ids:
                continue
            seen_ids.add(product_id)
            name = str(row.iloc[2]) if str(row.iloc[2]) != "nan" else ""
            if not name:
                continue

            body_html = str(row.iloc[17])
            product_type_raw = str(row.iloc[14]) if str(row.iloc[14]) != "nan" else ""

            doc = {
                "_id": f"product_{int(product_id)}",
                "cyberbiz_id": int(product_id),
                "name": re.sub(r"^[△▲⊕★◆]+", "", name).strip(),
                "brand": extract_brand(body_html),
                "category": CATEGORY_MAP.get(product_type_raw, "其他"),
                "category_code": product_type_raw,
                "vendor": str(row.iloc[15]) if str(row.iloc[15]) != "nan" else "",
                "price": float(row.iloc[28]) if str(row.iloc[28]) != "nan" else 0,
                "list_price": float(row.iloc[29]) if str(row.iloc[29]) != "nan" else 0,
                "sku": str(row.iloc[38]) if str(row.iloc[38]) != "nan" else "",
                "slogan": str(row.iloc[7]) if str(row.iloc[7]) != "nan" else "",
                "brief": strip_html(str(row.iloc[9]))[:300],
                "in_stock": True,
                "source": "cyberbiz_export",
            }
            products.append(doc)

        return products

    def import_to_mongodb(
        products: list, mongo_uri: str, db_name: str = "cosmetic_rag"
    ):
        client = MongoClient(mongo_uri)
        db = client[db_name]
        col = db["products"]

        ops = [UpdateOne({"_id": p["_id"]}, {"$set": p}, upsert=True) for p in products]
        result = col.bulk_write(ops)
        print(
            f"✅ 匯入完成：upserted={result.upserted_count}, modified={result.modified_count}"
        )
        client.close()

    if __name__ == "__main__":
        XLSX_PATH = "/path/to/商品列表.xlsx"  # 改成你的路徑
        MONGO_URI = os.getenv("MONGODB_URI")  # .env 裡設定

        products = parse_products(XLSX_PATH)
        print(f"解析商品: {len(products)} 筆")
        import_to_mongodb(products, MONGO_URI)


if __name__ == "__main__":
    main()
