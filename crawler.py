import json
import os
import requests
from datetime import datetime

# 1. 基本設定
API_KEY = "fc-a86121bfa30048ac944bf0f904f2bde5"
TARGET_URL = 'https://incidecoder.com/ingredients/salicylic-acid'
ENDPOINT = "https://api.firecrawl.dev/v1/scrape"

# 取得網址最後一個單字作為檔名 (例如 glycolic-acid)
ingredient_slug = TARGET_URL.split('/')[-1]

# 2. 定義 LLM 結構化 Schema
extract_schema = {
    "type": "object",
    "properties": {
        "成分英文名": {"type": "string"},
        "INCI 名稱": {"type": "string", "description": "Extract from 'Chemical/IUPAC Name'"},
        "正規化名稱": {"type": "string", "description": "CAS number"},
        "別名": {"type": "string", "description": "Also-called-like-this"},
        "成分類型": {
            "type": "array", 
            "items": {"type": "string"},
            "description": "e.g., exfoliant, buffering. Tag as '酸類' if applicable."
        },
        "常見功效": {
            "type": "array", 
            "items": {"type": "string"},
            "description": "Combine 'What-it-does' and 'Quick Facts'."
        },
        "適合哪些膚質或問題": {
            "type": "array", 
            "items": {"type": "string"},
            "description": "Extract specific skin concerns like 'Acne', 'Blackheads', 'Whiteheads', 'Oily skin'. Avoid vague terms like 'Problem skin' if more specific ones are available."
        }, # <-- 這裡原本漏了括號
        "不適合哪些膚質或情境": {
            "type": "string", # 這裡維持 string 或改為 array (若要改 array，type 必須改)
            "description": "Identify types that should AVOID this based on context (e.g., sensitive/rosacea)."
        },
        "常見風險": {
            "type": "string",
            "description": "Mention potential side effects like stinging, redness, or dryness. Also note if aspirin-allergic individuals should be cautious due to chemical similarity."
        },
        "使用注意事項": {"type": "string", "description": "Concentration and pH requirements."},
        "禁忌": {"type": "string"}
    },
    "required": ["成分英文名", "適合哪些膚質或問題", "不適合哪些膚質或情境"]
}

# 3. 準備 API 請求內容
headers = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

payload = {
    "url": TARGET_URL,
    "formats": ["markdown", "extract"],
    "extract": {
        "schema": extract_schema,
        "prompt": (
            "You are a professional cosmetic chemist. Analyze the ingredient text with high logical precision: "
            "1. DISTINGUISH SUITABILITY: If a skin type is advised to use alternatives (e.g., 'If rosacea, choose BHA instead'), strictly categorize it as UNSUITABLE. "
            "2. SAFETY FIRST: Extract all warnings, including stinging sensations and allergen alerts (like aspirin similarity). "
            "3. CLEAN OUTPUT: Remove technical artifacts like [more], [less], backslashes, or URLs from the text. "
            "4. SPECIFICITY: Prefer specific skin conditions (e.g., 'Blackheads') over general terms (e.g., 'Problem skin')."
        )
    }
}

# 4. 發送請求
print(f"🚀 正在發送請求至 Firecrawl API: {TARGET_URL}")

response = requests.post(ENDPOINT, headers=headers, json=payload)

if response.status_code == 200:
    result = response.json().get("data", {})
    
    # 建立目錄
    os.makedirs('data/raw_markdown', exist_ok=True)
    os.makedirs('data/processed_json', exist_ok=True)

    # A. 儲存原始 Markdown
    md_content = result.get('markdown', '')
    if md_content:
        with open(f'data/raw_markdown/{ingredient_slug}.md', 'w', encoding='utf-8') as f:
            f.write(md_content)
        print(f"📄 原始 Markdown 已存至 data/raw_markdown/{ingredient_slug}.md")

    # B. 處理 JSON
    final_json = result.get('extract', {})
    if final_json:
        # 補充固定欄位
        final_json["最後核對時間"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        
        # 儲存 JSON
        save_path = f'data/processed_json/{ingredient_slug}_master.json'
        with open(save_path, 'w', encoding='utf-8') as f:
            json.dump(final_json, f, ensure_ascii=False, indent=4)
        
        print(f"✨ 結構化 JSON 已存至 {save_path}")
        
        # 即時預覽
        print("\n--- 語意判斷預覽 ---")
        print(f"適合: {final_json.get('適合哪些膚質或問題')}")
        print(f"不適合: {final_json.get('不適合哪些膚質應注意') or final_json.get('不適合哪些膚質或情境')}")
else:
    print(f"❌ API 請求失敗 (狀態碼: {response.status_code})")
    print(f"錯誤訊息: {response.text}")