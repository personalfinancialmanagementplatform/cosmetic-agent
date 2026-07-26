"""
Skin Slot Extraction Tool
檔案路徑：tools/agent/tracking/skin_extract_tool.py
職責：將使用者這句話交給 TAIDE，擷取結構化 JSON，再由 Python 合併回原草稿並進行 Pydantic 驗證
"""

import json
import re
from datetime import date as Date
from typing import Dict, Any

from schemas.tracking_schema import RecordDraft

# 直接在 Tool 內建立專屬的 System Prompt
# 設計原則（依實測結果調整）：
#   - 不把「目前草稿」餵給模型，隻讓模型讀「這句話」，避免 TAIDE 把草稿內容當成既事實在直接複製/幻覺出使用者根本沒提到的欄位。
#   - 欄位合併（沿用舊草稿值）改成在下面的 Python 邏輯做，不再依賴模型自己維持草稿。
#   - few-shot 範例改成「錯誤示範 + 正確示範」的對比形式，並明確聲明範例與目前對話無關、禁止照抄範例數值，降低 TAIDE 把範例內容直接抄進輸出的幻覺傾向。
SYSTEM_PROMPT = """你是一位專業的膚況紀錄資料結構化擷取助理。
你的任務是隻根據【使用者最新的這句話】，擷取膚況紀錄欄位。

【今日日期】
{today}

【重要規則】
- 只能根據這句話「明確提到」或「可直接推算」的內容填寫欄位。
- 這句話沒提到的欄位，一律回傳 null，不要猜測、不要延續之前的假設或草稿。
- 不要參考、不要照抄之前對話或範例中出現過的任何欄位值。

【欄位擷取與映射規則】
請根據這句話提取以下欄位（沒提到的欄位回傳 null）：

1. intent (意圖)：只有這句話「明確」是以下情況才填寫，否則回傳 null：
   - "query": 查詢過去紀錄 (例如：「查看最近紀錄」、「我之前有長痘痘嗎」)
   - "report": 查看分析圖表/報表 (例如：「看膚況分析表」、「產生報告」)
   - "update": 修改紀錄 (例如：「把部位改成下巴」)
   - "delete": 刪除紀錄 (例如：「刪掉上一筆」)
2. issue (肌膚問題):
   - "acne": 痘痘 / 粉刺 / 丘疹
   - "dryness": 乾燥 / 脫皮 / 緊繃
   - "redness": 泛紅 / 紅腫 / 過敏
   - "oiliness": 出油 / 冒油
   - "itching": 搔癢 / 癢
   - "dark_spot": 斑點 / 痘疤 / 暗沉
   - "other": 其他問題
3. zone (發生位置):
   - "t_zone": T字部位 / 額頭 / 鼻子 / 鼻翼
   - "left_cheek": 左臉頰 / 左臉
   - "right_cheek": 右臉頰 / 右臉
   - "chin": 下巴 / 嘴周 / 人中
4. severity (嚴重程度)：1-5 的整數，這句話明確提到分數或程度才填寫。
5. onset_date (開始發生的日期):
   - 格式為 YYYY-MM-DD。若提到「昨天」、「前天」，請根據【今日日期】推算。
6. duration_days (持續天數):
   - 整數 (例如：「持續3天了」-> 3)
7. products (使用的保養品列表):
   - 字串陣列，例如 ["保濕精華", "茶樹凝膠"]
8. note (補充描述):
   - 其他未在上述欄位的文字描述

【範例：只能依這句話填寫，不可以自己補上沒提到的欄位】
這兩個示範只是用來說明規則，與現在真正的對話完全無關，欄位值不可以照抄。

使用者這句話：「我最近皮膚一直長痘痘」
❌ 錯誤輸出（自己編造了沒提到的 severity 和 zone）：
{{"issue": "acne", "severity": 3, "zone": "chin"}}
✅ 正確輸出（只填有提到的 issue）：
{{"issue": "acne"}}


使用者這句話：「這幾天皮膚感覺不太好」
❌ 錯誤輸出（沒提到任何部位，卻自己猜一個 zone）：
{{"zone": "t_zone"}}
✅ 正確輸出（沒提到部位就維持 null，不要自己選一個常見的部位當答案）：
{{}}
【輸出格式規範】
- 必須且只能回傳一個合法且純粹的 JSON 物件。
- 嚴禁包含任何 Markdown 格式標記（例如：不要寫 ```json ... ```）。
- 嚴禁包含任何解釋、招呼語或前後綴文字。"""


def _first_json(text: str) -> str:
    """從 LLM 的回覆文字中清理並抓出第一個 { ... } JSON 字串"""
    text = re.sub(r"```(?:json)?", "", text).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no json in llm output")
    return m.group(0)


def extract_skin_draft_from_message(llm_client: Any, draft: Dict[str, Any], message: str) -> Dict[str, Any]:
    """
    [Tool] 呼叫 TAIDE 從使用者這句話中擷取結構化資料，並合併回原草稿

    注意：不把 draft 餵給模型（避免模型照抄/幻覺），草稿的沿用改由下面的
    Python 字典合併負責。
    """
    system_content = SYSTEM_PROMPT.format(today=str(Date.today()))

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": message},
    ]

    for _ in range(3):  # 解析或驗證失敗時最多重試 3 次
        try:
            raw = llm_client.chat(messages)
            data = json.loads(_first_json(raw))

            merged = {**draft, **{k: v for k, v in data.items() if v not in (None, "", [])}}

            return RecordDraft(**merged).model_dump(mode="json")
        except Exception:
            continue

    return draft