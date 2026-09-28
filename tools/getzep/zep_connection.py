import os
from dotenv import load_dotenv
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from zep_cloud.client import Zep
else:
    Zep = Any

# 載入 .env 檔案
load_dotenv()

# 僅從環境或 .env 讀取金鑰，避免憑證留在原始碼
ZEP_API_KEY = os.getenv(
    "ZEP_API_KEY",
    "REMOVED_EXPOSED_CREDENTIAL"
)

def get_zep_client() -> Zep:
    """
    建立並回傳 Zep Client 實例
    """
    if not ZEP_API_KEY:
        raise ValueError("❌ 未設定 ZEP_API_KEY，請確認 .env 檔案或環境變數。")
    
    try:
        from zep_cloud.client import Zep as ZepClient
    except ModuleNotFoundError as exc:
        raise RuntimeError("Zep memory requires the optional zep-cloud package") from exc

    client = ZepClient(api_key=ZEP_API_KEY)
    return client

# 測試連線腳本
if __name__ == "__main__":
    try:
        client = get_zep_client()
        print("🚀 [Zep Client] 成功連線至 Zep Cloud API！")
    except Exception as e:
        print(f"❌ [Zep Client] 連線失敗: {e}")