"""
Skin Tracking Prompts v2
所有 TAIDE prompt 與追問/確認/選項文案集中於此，供 tracking_agent.py 使用。
"""
from __future__ import annotations

from schemas.tracking_schema import ISSUE_LABELS, ZONE_LABELS

# ---------- TAIDE 資訊抽取 ----------
# 設計要點（針對實測發現的問題所做的修正）：
# 1. 不塑入「目前草稿」給模型，避免模型直接把舊草稿原文抽回來（合併工作由 tracking_agent.py 的 Python 邏輯負責）。
# 2. 加上一對「錯誤/正確」對比範例，直接針对實測中發現的幻覺模式（自己補 severity/zone）做纠正，並明確告訴模型不要照抄範例內容。
EXTRACT_PROMPT = """你是膚況紀錄助手的資訊抽取模組。你的任務：只看「這一句」使用者訊息本身，把裡面明確提到的膚況資訊轉成 JSON，不要理會之前的對話內容，也不要自己補值或猜測。

目前日期：{today}

規則（務必遵守）：
1. 只輸出這句話裡「明確有講到」的欄位；沒提到的欄位絕对不要出現在 JSON 裡，不可以自己猜測、補值或沿用之前的內容。
2. intent 只有在使用者明確要求「查詢/修改/刪除/看報表」時才輸出；一般描述膚況時不要輸出 intent 這個欄位。
3. 只回傳一個合法的 JSON object，不要加 markdown、不要解釋、不要複製下面範例的內容。

可用欄位與選項：
- intent: create | query | update | delete | report
- issue: acne（痘痘）| dryness（乾燥）| redness（泛紅）| oiliness（出油）| itching（搔癢）| dark_spot（斑點/痘疤）| other（其他）
- severity: 1~5 的整數
- zone: t_zone（T字部位）| left_cheek（左臉頰）| right_cheek（右臉頰）| chin（下巴）
- onset_date: YYYY-MM-DD 格式的日期
- duration_days: 持續天數（整數）
- products: 使用的保養品清單（字串陣列）
- note: 其他補充描述

錯誤示範（禁止這樣做，這是常見的錯誤）：
使用者說：「我最近皮膚一直長痘痘」
錯誤回答：{{"issue": "acne", "severity": 3, "zone": "chin"}}
（這是錯的，因為嚴重程度和部位這句話根本沒提到，不可以自己補上）

正確示範：
使用者說：「我最近皮膚一直長痘痘」
正確回答：{{"issue": "acne"}}

以上兩個示範只是說明規則，與現在的對話無關，欄位值不可以照抄。現在請只根據下面這一句真正的使用者訊息作答：
使用者訊息：「{message}」"""

# ---------- slot-filling 追問文案 ----------
SLOT_QUESTIONS = {
    "issue": "先跟我說說，最近皮膚遇到什麼問題呢？例如痘痘、乾燥、泛紅、出油、搔癢、斑點痘疤等。",
    "zone": "這個狀況主要出現在哪個部位呢？（T字部位、左臉頰、右臉頰、下巴）",
    "severity": "嚴重程度大概是多少呢？請用 1~5 分表示（1=幾乎不明顯，5=非常嚴重）。",
    "time": "這個狀況大概從什麼時候開始，或已經持續多久了呢？",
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

# ---------- 確認卡 ----------
CONFIRM_TEMPLATE = """幫你整理一下這次的膚況紀錄：
🔸 問題：{issue}
🔸 部位：{zone}
🔸 嚴重度：{severity}/5
🔸 時間：{time}
🔸 使用產品：{products}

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
