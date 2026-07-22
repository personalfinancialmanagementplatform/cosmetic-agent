import os
from dotenv import load_dotenv
from zep_cloud.client import Zep

# 載入 .env 檔案
load_dotenv()

# 優先讀取環境變數，若無則以傳入的金鑰作為預設值
ZEP_API_KEY = os.getenv(
    "ZEP_API_KEY",
    "z_1dWlkIjoiMmM3YjI0OTgtZjA2Ny00YzM3LWI0YTctYzQzZTY1ZjUwNTRlIn0.o04_Z0mN7vbmLqdkRNWcEag9pU3I3iEyQDwFCO0p-rsYgw6P3RFvO0OnFhSOAB95dMiqqm159vdJFvzC99SMQQ"
)

def get_zep_client() -> Zep:
    """
    建立並回傳 Zep Client 實例
    """
    if not ZEP_API_KEY:
        raise ValueError("❌ 未設定 ZEP_API_KEY，請確認 .env 檔案或環境變數。")
    
    client = Zep(api_key=ZEP_API_KEY)
    return client

# 測試連線腳本
if __name__ == "__main__":
    try:
        client = get_zep_client()
        print("🚀 [Zep Client] 成功連線至 Zep Cloud API！")
    except Exception as e:
        print(f"❌ [Zep Client] 連線失敗: {e}")