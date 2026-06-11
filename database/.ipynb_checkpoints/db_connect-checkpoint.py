import pymongo
from pymongo import MongoClient

class CosmeticDB:
    def __init__(self):
        # 💡 請將 <db_password> 換成妳為該使用者設定的密碼
        # 建議使用 sophia20050202_db_user 或 chiao_db_user
        self.uri ="mongodb+srv://sophia20050202_db_user:191516@cluster0.csgpxpp.mongodb.net/?appName=Cluster0"
        self.db_name = "cosmetic_db"
        
        try:
            self.client = MongoClient(self.uri)
            self.db = self.client[self.db_name]
            # 檢查連線
            self.client.admin.command('ping')
            print(f"✅ 成功連線至 MongoDB Cluster0，資料庫：{self.db_name}")
        except Exception as e:
            print(f"❌ 連線失敗，請檢查密碼或 IP 白名單：{e}")

    def get_collection(self, collection_name):
        return self.db[collection_name]

# 全域連線實例
db_instance = CosmeticDB()