from database.db_connect import db_instance

# 1. 檢查連線是否成功
if db_instance.db is not None:
    # 2. 試著列出所有 Collection (目前可能是空的)
    collections = db_instance.db.list_collection_names()
    print(f"目前資料庫中的表：{collections}")
    
    # 3. 測試寫入一筆測試資料到 ingredients 表
    test_col = db_instance.get_collection("ingredients")
    test_col.insert_one({"name": "測試成分", "status": "連線成功"})
    print("✅ 測試資料寫入成功！")
    
    # 4. 讀取剛才那筆資料
    data = test_col.find_one({"name": "測試成分"})
    print(f"抓回來的資料：{data}")
else:
    print("❌ 連線實例建立失敗")