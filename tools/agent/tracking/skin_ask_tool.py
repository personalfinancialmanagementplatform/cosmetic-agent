"""
Skin Ask Tool (TAIDE LLM 版)
檔案路徑：tools/agent/tracking/skin_ask_tool.py
職責：當使用者說明過度模糊或缺少必要欄位（部位、問題、發生時間）時，
      呼叫 TAIDE 模型動態生成自然、同理心強的追問語句與 Quick Replies。
"""

import json
import re
from typing import Dict, Any, Optional
from schemas.tracking_schema import RecordDraft

SYSTEM_PROMPT = """你是一位親切、專業的皮膚護理助手。
使用者正在記錄他們的膚況，但目前的資訊還不夠完整。

【目前紀錄草稿】
{draft_json}

【缺少的主要欄位】
{missing_slots}

【使用者最新輸入】
「{user_message}」

【任務指示】
請針對【缺少的主要欄位】，生成一句簡短、溫暖且自然的追問，並提供 2~4 個常見的快速回覆選項 (Quick Replies)。

【輸出 JSON 格式規範】
必須且只能回傳純 JSON 物件，格式如下：
{{
  "question": "追問語句（例如：請問這些痘痘主要長在臉上的哪個部位呢？例如下巴、兩頰或T字部位？）",
  "quick_replies": [
    {{"label": "下巴", "value": "長在下巴"}},
    {{"label": "兩頰", "value": "長在兩頰"}},
    {{"label": "T字部位", "value": "長在T字部位"}}
  ]
}}
請勿包含任何 Markdown 標籤 (如 ```json) 或多餘文字。"""


def _clean_json(text: str) -> str:
    """清理 LLM 回傳字串中的 Markdown 標籤"""
    text = re.sub(r"```(?:json)?", "", text).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("No JSON found in LLM response")
    return m.group(0)


def generate_followup_question(
    llm_client: Any, 
    draft_dict: Dict[str, Any], 
    user_message: str
) -> Dict[str, Any]:
    """
    [Tool] 檢查草稿缺失，並透過 TAIDE LLM 生成動態追問與選項。
    回傳範例：
    {
      "needs_ask": True,
      "slot": "zone",
      "question": "請問長在哪個部位呢？",
      "quick_replies": [...]
    }
    """
    draft = RecordDraft(**draft_dict)
    missing = draft.missing_slots()

    # 若所有必填欄位都齊全，不需要追問
    if not missing:
        return {"needs_ask": False}

    # 取得優先追問的欄位
    target_slot = missing[0]

    # 組裝提示詞呼叫 TAIDE
    prompt = SYSTEM_PROMPT.format(
        draft_json=json.dumps(draft_dict, ensure_ascii=False),
        missing_slots=", ".join(missing),
        user_message=user_message,
    )

    try:
        # 呼叫 TAIDE 生成追問
        raw_res = llm_client.chat([{"role": "user", "content": prompt}])
        llm_data = json.loads(_clean_json(raw_res))

        return {
            "needs_ask": True,
            "slot": target_slot,
            "question": llm_data.get("question", "可以再跟我說說詳細的膚況狀況嗎？"),
            "quick_replies": llm_data.get("quick_replies", []),
        }
    except Exception as e:
        # LLM 生成異常時的預設備援 (Fallback)
        fallback_questions = {
            "issue": "請問皮膚目前主要是什麼情況呢？（例如：長痘痘、泛紅、乾癢或出油）",
            "zone": "請問這個膚況主要出現在哪個部位呢？（例如：下巴、兩頰、T字部位）",
            "duration_days": "請問這個狀況大約持續幾天了呢？",
        }
        return {
            "needs_ask": True,
            "slot": target_slot,
            "question": fallback_questions.get(target_slot, "可以多說明一些膚況細節嗎？"),
            "quick_replies": [],
        }