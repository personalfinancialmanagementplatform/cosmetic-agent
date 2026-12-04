"""Manual legacy data maintenance; never run as an automated test."""


def main():
    """
    根據商品名稱自動判斷品類，更新 MongoDB products collection
    """
    import os

    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise SystemExit("MONGODB_URI is required; no connection or model was started.")
    if not uri.startswith(("mongodb://", "mongodb+srv://")):
        raise SystemExit("MONGODB_URI must use mongodb:// or mongodb+srv://.")

    from pymongo import MongoClient, UpdateOne


    KEEP_CODES = {
        "41501化妝水",
        "40809面膜",
        "60707臉部保養",
        "40620韓國保養",
        "41402洗面乳",
        "40304潤肌精",
        "40309雪肌精",
        "41503乳液.霜",
        "41502精華液",
        "40725寵愛之名",
        "40202Allie",
        "40706Neogence",
        "40603松山油脂",
    }

    KEEP_EMPTY_CODE = {
        "Quality 1st 皇后面膜7入-A醇抗老(紅)",
        "BEAUSTA CICA積雪草乳霜15ml",
        "BEAUSTA CICA積雪草乳霜50ml",
        "BEAUSTA CICA積雪草面膜",
        "BEAUSTA CICA積雪草化妝水150ml",
        "韓國Curesys Acvita沙棘水高效淨白淡斑精華",
        "韓國Curesys Acvita B5重點淨白淡斑修護霜",
        "韓國Faith in Face浴後超水嫩凝膠面膜",
        "韓國Faith in Face粉刺無蹤蛋白霜泡沫洗面乳",
        "韓國It's Skin胜月太膠原蛋白洗面乳",
        "韓國It's Skin能量10配方PO毛孔緊緻精華液",
        "韓國It's Skin能量10配方VC淡斑煥膚精華液",
        "韓國It's Skin能量10配方LI甘草舒敏精華液",
        "韓國It's Skin能量10配方CO彈力保濕精華液",
        "韓國It's Skin能量10配方Q10撫紋抗皺精華液",
        "韓國It's Skin能量10配方LI甘草舒敏凝霜",
        "韓國It's Skin能量10配方LI甘草舒敏果凍棉片",
        "韓國It's Skin蝸牛玻尿酸面膜",
        "韓國It's Skin蝸牛膠原蛋白面膜",
        "韓國Neer.G血橙煥亮精華",
        "韓國Neer.G馬鈴薯舒緩水洗式面膜",
        "韓國Neer.G胡蘿蔔蘋果晶亮水洗式面膜",
    }

    FORCE_CATEGORY = {
        "潤肌精植淬白浸潤淨白組(滋潤型乳液145ml+玻尿酸洗顏霜129ml)": "乳液",
        "潤肌精植淬白柔白補水前導組(滋潤型化妝水195ml+玻尿酸洗顏霜129ml)": "化妝水",
        "雪肌精澄白薏透煥采淨肌組": "乳液",
        "松山油脂L&B佛手柑身體磨砂膏": None,  # 排除
    }

    def guess_category(name: str) -> str:
        n = name

        # 洗面乳（優先）
        if any(k in n for k in ["洗面", "洗顏", "泡洗", "潔顏", "卸妝", "潔淨露"]):
            return "洗面乳"

        # 防曬
        if any(k in n for k in ["防曬", "UV", "SPF"]):
            return "防曬乳"

        # 面膜（含水洗式）
        if any(k in n for k in ["面膜", "眼膜", "水洗式"]):
            return "面膜"

        # 保濕棉片
        if any(k in n for k in ["棉片", "調理棉"]):
            return "保濕棉片"

        # 精華液（排除精華水、精華乳、精華霜、精華化妝水）
        if any(k in n for k in ["精華液", "安瓶", "超導液", "原液"]):
            return "精華液"
        if "精華" in n and not any(
            k in n for k in ["精華水", "精華乳", "精華霜", "精華凍膜", "精華化妝水"]
        ):
            return "精華液"

        # 化妝水（含精華水、精華化妝水）
        if any(
            k in n
            for k in [
                "化妝水",
                "美容液",
                "噴霧水",
                "精華水",
                "滲透水",
                "精華化妝水",
                "噴霧",
            ]
        ):
            return "化妝水"

        # 乳液/乳霜
        if any(
            k in n
            for k in [
                "乳液",
                "乳霜",
                "面霜",
                "凝霜",
                "修護霜",
                "保濕霜",
                "水凝凍",
                "凍膜",
                "凝膠",
                "乳",
                "霜",
                "淨肌組",
            ]
        ):
            return "乳液"

        return "其他"

    client = MongoClient(uri)
    col = client["cosmetic_rag"]["products"]
    products = list(col.find({}, {"_id": 1, "name": 1, "category_code": 1}))

    ops = []
    preview_keep = []
    preview_exclude = []
    seen_names = set()

    for p in products:
        code = p.get("category_code", "")
        name = p.get("name", "")

        # 跳過重複商品名稱
        if name in seen_names:
            continue
        seen_names.add(name)

        # FORCE_CATEGORY 中 value 為 None 代表強制排除
        if name in FORCE_CATEGORY and FORCE_CATEGORY[name] is None:
            preview_exclude.append((name, code))
            ops.append(UpdateOne({"_id": p["_id"]}, {"$set": {"exclude": True}}))
            continue

        should_keep = (code in KEEP_CODES) or (code == "" and name in KEEP_EMPTY_CODE)

        if should_keep:
            new_category = FORCE_CATEGORY.get(name) or guess_category(name)
            preview_keep.append((name, code, new_category))
            ops.append(
                UpdateOne(
                    {"_id": p["_id"]},
                    {"$set": {"category": new_category, "exclude": False}},
                )
            )
        else:
            preview_exclude.append((name, code))
            ops.append(UpdateOne({"_id": p["_id"]}, {"$set": {"exclude": True}}))

    print("=== 保留商品 ===")
    for name, code, cat in preview_keep:
        print(f"  [{cat}] {name[:45]}")

    print(f"\n=== 排除商品（共 {len(preview_exclude)} 筆，前10筆）===")
    for name, code in preview_exclude[:10]:
        print(f"  {name[:45]}")
    if len(preview_exclude) > 10:
        print(f"  ...還有 {len(preview_exclude) - 10} 筆")

    print(f"\n保留: {len(preview_keep)} 筆 | 排除: {len(preview_exclude)} 筆")
    confirm = input("\n確認更新 MongoDB？(y/n): ")
    if confirm.lower() == "y":
        result = col.bulk_write(ops)
        print(f"✅ 更新完成：{result.modified_count} 筆")
    else:
        print("取消，未更新")

    client.close()


if __name__ == "__main__":
    main()
