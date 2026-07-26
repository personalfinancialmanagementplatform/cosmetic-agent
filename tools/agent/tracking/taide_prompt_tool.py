"""
TAIDE Follow-up Prompt Refiner Tool
檔案路徑：tools/agent/tracking/taide_prompt_tool.py
職責：將缺漏的 Slot 結構化資料，封裝為專屬 TAIDE 模型的 Prompt 指令，並直接發送 HTTP 請求取得 TAIDE 生成的自然回覆
"""

import requests
from typing import List, Dict, Any


def generate_taide_followup_prompt(issue: str, missing_slots: List[str], raw_user_query: str = "") -> str:
    """
    [內部輔助函式] 建立給 TAIDE 模型的動態追問 System Prompt
    """
    slot_mapping = {
        "zone": "具體位置（例如：額頭鼻子T字區、左臉頰區、右臉頰區、下巴嘴周區）",
        "severity": "嚴重程度（例如：輕微、中度紅腫、嚴重痛感）",
        "occurrence_time": "什麼時候發生的（例如：今天早上、昨天洗完臉後）",
        "duration": "持續時間或發生多久了（例如：持續3天了、大約2小時）"
    }

    missing_desc = [slot_mapping.get(slot, slot) for slot in missing_slots]
    missing_str = "\n".join([f"• {item}" for item in missing_desc])

    system_prompt = f"""你是一位專業、親切且富有同理心的【美容皮膚專科藥劑師】。
使用者剛剛提到他們的皮膚狀況：『{issue}』。

為了幫使用者完成準確的皮膚狀況紀錄，我們還需要補齊以下缺漏的資訊：
{missing_str}

【回覆規則】
1. 請以溫柔關懷的口吻回應，先簡短安慰使用者（例如：辛苦了、這幾天要注意清潔喔）。
2. 將上述缺漏的資訊，自然地融合成 1~2 個追問句子，不要用死板的列點問答。
3. 語氣要像是在跟朋友聊天，鼓勵使用者提供詳細狀況。
4. 字數請控制在 100 字以內，繁體中文回覆。"""

    return system_prompt.strip()


def get_taide_followup_response(
    issue: str, 
    missing_slots: List[str], 
    user_query: str = "",
    taide_api_url: str = "http://localhost:8003/v1/chat/completions"
) -> Dict[str, Any]:
    """
    [Tool 核心進入點] 產生 Prompt 並直接連線 TAIDE API 取得真實文字回應
    """
    # 1. 組裝 System Prompt
    system_prompt = generate_taide_followup_prompt(issue, missing_slots, user_query)
    
    # 2. 建立 HTTP API Payload
    payload = {
        "model": "taide-12b",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_query or f"我最近皮膚{issue}"}
        ],
        "temperature": 0.7,
        "max_tokens": 200
    }
    
    # 3. 發送 HTTP POST 請求向地端 TAIDE API 拿資料
    try:
        response = requests.post(taide_api_url, json=payload, timeout=10)
        response.raise_for_status()
        res_json = response.json()
        
        # 解析 TAIDE 產出的自然對話文字
        taide_reply = res_json["choices"][0]["message"]["content"].strip()
        
        return {
            "status": "SUCCESS",
            "system_prompt_used": system_prompt,
            "taide_response": taide_reply
        }
        
    except Exception as e:
        # API 連線失敗時的 fallback 處理
        return {
            "status": "ERROR",
            "system_prompt_used": system_prompt,
            "error_message": str(e),
            "taide_response": f"收到！為了幫您做最準確的紀錄，想請問這個{issue}長在什麼位置？大概持續多久、什麼時候開始的呢？"
        }