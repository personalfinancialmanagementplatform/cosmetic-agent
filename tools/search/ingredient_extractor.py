import requests
import json

class TAIDEIngredientExtractor:
    def __init__(self):
        self.api_url = "http://localhost:8003/v1/chat/completions"

    def extract_ingredient(self, text: str) -> str:
        """
        利用 TAIDE-12B 進行 Few-Shot 實體提取 (Entity Extraction)
        """
        system_prompt = """你是一個專業的化妝品與化學成分標籤提取器。
請仔細閱讀使用者給你的句子，找出「其中客人想詢問或查詢的護膚成分名稱」（例如：積雪草、水楊酸、維他命C等）。

🚨 執行規則：
1. 只能輸出被提取出來的「成分名稱本身」（例如：積雪草）。
2. 如果找不到任何成分，請直接輸出：None
3. 禁止輸出任何多餘的解釋、標點符號、括號或贅字（例如不要回答「提取出來的成分是：積雪草」）。

=========================================
💡 參考範例 (Few-shot Examples)：

範例 ：
使用者輸入：請問這款乳液有包含水楊酸嗎？
輸出：水楊酸
=========================================
"""
        
        payload = {
            "model": "taide-12b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"請從以下句子中提取出最核心的保養成分名稱：\n「{text}」"}
            ],
            "temperature": 0.0, # 設為 0 最具備穩定度，強制模型照抄範例格式
            "max_tokens": 20
        }

        try:
            res = requests.post(self.api_url, json=payload, timeout=10)
            if res.status_code == 200:
                result = res.json()["choices"][0]["message"]["content"].strip()
                # 去除可能殘留的標點符號與前後換行
                cleaned = result.replace("「", "").replace("」", "").replace("'", "").replace('"', "")
                return None if cleaned.upper() == "NONE" else cleaned
        except Exception as e:
            print(f"[WARNING] TAIDE 成分提取器呼叫失敗: {e}")
        
        return None

# 實例化供外部 import 呼叫
taide_extractor = TAIDEIngredientExtractor()