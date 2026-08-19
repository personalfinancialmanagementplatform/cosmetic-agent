"""User-facing questions, confirmations and quick replies for Skin Tracking."""
from __future__ import annotations

from schemas.tracking_schema import ISSUE_LABELS, ZONE_LABELS

# ---------- slot-filling 追問文案 ----------
SLOT_QUESTIONS = {
    "issue": "先跟我說說，最近皮膚遇到什麼問題呢？例如痘痘、乾燥、泛紅、出油、搔癢、斑點痘疤等。",
    "zone": "這個狀況主要出現在哪個部位呢？（T字部位、左臉頰、右臉頰、下巴）",
    "severity": "嚴重程度大概是多少呢？請用 1~5 分表示（1=幾乎不明顯，5=非常嚴重）。",
    "time": "這個狀況大概從什麼時候開始，或已經持續多久了呢？",
}

SLOT_CARD_TITLES = {
    "issue": "選擇膚況問題",
    "zone": "選擇出現部位",
    "severity": "選擇嚴重程度",
    "time": "選擇持續時間",
}

SLOT_QUICK_REPLIES = {
    "issue": [{"label": label, "value": label} for label in ISSUE_LABELS.values()],
    "zone": [{"label": label, "value": label} for label in ZONE_LABELS.values()],
    "severity": [{"label": str(i), "value": str(i)} for i in range(1, 6)],
    "time": [
        {"label": "今天開始", "value": "今天開始"},
        {"label": "3天前開始", "value": "3天前開始"},
        {"label": "一週前開始", "value": "一週前開始"},
        {"label": "一個月以上", "value": "一個月以上"},
    ],
}

# ---------- 保養品追問 ----------
OPTIONAL_QUESTION = "有沒有正在使用什麼保養品或產品呢？可以直接跟我說產品名稱；如果沒有的話，回覆「沒有」就可以了。"

# ---------- 穩定狀態確認 ----------
STABILITY_CONFIRM_QUESTION = "你提到目前狀況差不多，想確認一下：你的意思是膚況維持穩定嗎？"

STABILITY_CONFIRM_QUICK_REPLIES = [
    {"label": "是，維持穩定", "value": "confirm_stable"},
    {"label": "先只記錄", "value": "record_only"},
]

# ---------- 確認卡 ----------
CONFIRM_TEMPLATE = """幫你整理一下這次的膚況紀錄：
🔸 問題：{issue}
🔸 部位：{zone}
🔸 嚴重度：{severity}/5
🔸 時間：{time}
🔸 使用產品：{products}
🔸 紀錄狀態：{record_status}

請確認以上內容是否正確？回「確認」就會幫你記錄下來，或跟我說要修改哪個部分。"""

CONFIRM_QUICK_REPLIES = [
    {"label": "✅ 確認", "value": "確認"},
    {"label": "✏️ 修改", "value": "修改"},
    {"label": "❌ 取消", "value": "取消"},
]

# ---------- 報表白話總結 ----------
REPORT_SUMMARY_PROMPT = """你是膚況分析助手。以下是使用者近期膚況紀錄的統計數據（JSON），請用不超過 100 字的白話文字，簡短總結整體趨勢與保養建議，不要用條列格式，不要提供醫療診斷。

統計數據：{stats_json}

請直接輸出總結文字，不要加任何前綴或解釋。"""
