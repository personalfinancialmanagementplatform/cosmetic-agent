import json
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from models.taide_client import TaideClient


class SkinInsightAgent:
    """
    LLM-driven Skin Insight Agent

    負責：
    1. 讀取使用者膚況紀錄
    2. 交給 LLM 生成完整膚況觀察報告
    3. 生成下一步追問
    4. 避免醫療診斷與療效宣稱

    注意：
    統計資料只當 context，不用 if-else 寫死結論。
    """

    def __init__(self, db, taide_client: Optional[TaideClient] = None):
        self.db = db
        self.taide = taide_client or TaideClient()

    def generate_report(
        self,
        user_id: str,
        period_days: int = 30,
        user_question: Optional[str] = None
    ) -> dict:
        context = self.build_context(
            user_id=user_id,
            period_days=period_days
        )

        prompt = self.build_report_prompt(
            context=context,
            user_question=user_question
        )

        try:
            raw = self.taide.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是藥妝平台的 Skin Insight Agent。"
                            "你要像專業但親切的美肌顧問，根據使用者的主觀膚況紀錄生成觀察報告。"
                            "禁止醫療診斷、禁止說產品造成症狀、禁止宣稱療效。"
                            "只輸出合法 JSON。"
                        )
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                max_tokens=1600,
                temperature=0.3
            )

            data = self.extract_json(raw)

            if not data:
                return self.fallback_report(context)

            result = {
                "ok": True,
                "user_id": user_id,
                "period_days": period_days,
                "report": data,
                "context_used": context,
                "created_at": datetime.now(timezone.utc)
            }

            self.db["skin_insight_reports"].insert_one(result.copy())

            result["_id"] = None
            return result

        except Exception as e:
            return {
                "ok": False,
                "error": str(e),
                "fallback": self.fallback_report(context)
            }

    def build_context(self, user_id: str, period_days: int) -> dict:
        now = datetime.now(timezone.utc)
        since = now - timedelta(days=period_days)

        logs = list(
            self.db["skin_logs"]
            .find({
                "user_id": user_id,
                "created_at": {"$gte": since},
                "status": "active"
            })
            .sort("created_at", 1)
        )

        product_sessions = list(
            self.db["product_usage_sessions"]
            .find({
                "user_id": user_id,
                "status": "active"
            })
        )

        clean_logs = []

        for log in logs:
            clean_logs.append({
                "created_at": str(log.get("created_at")),
                "face_area": log.get("face_area"),
                "condition": log.get("condition"),
                "severity": log.get("severity"),
                "note": log.get("note"),
                "raw_user_input": log.get("raw_user_input"),
                "linked_product_id": log.get("linked_product_id"),
                "linked_product_name": log.get("linked_product_name"),
                "confidence": log.get("confidence")
            })

        clean_products = []

        for session in product_sessions:
            clean_products.append({
                "tracking_session_id": session.get("tracking_session_id"),
                "product_id": session.get("product_id"),
                "product_name": session.get("product_name"),
                "start_date": str(session.get("start_date")),
                "status": session.get("status")
            })

        return {
            "user_id": user_id,
            "period_days": period_days,
            "skin_logs": clean_logs,
            "product_sessions": clean_products,
            "record_count": len(clean_logs)
        }

    def build_report_prompt(self, context: dict, user_question: Optional[str]) -> str:
        return f"""
你現在要根據以下使用者膚況紀錄，產生一份「肌膚觀察報告」。

重要限制：
- 這不是醫療診斷。
- 不能說「你有某疾病」。
- 不能說「某產品造成某症狀」。
- 只能說「在某產品觀察期間，較常記錄到某感受」。
- 可以提出保養觀察方向，但不能宣稱治療效果。
- 要像 ChatGPT 一樣自然、有推理、有脈絡，不要像制式表格。
- 報告要能給前端 UI 使用，所以輸出 JSON。
- 如果資料不足，要明確說資料不足，並提出下一步該問什麼。
- 請根據紀錄內容主動產生 insight，不要只做 count 統計。

使用者問題：
{user_question or "使用者想查看近期完整膚況觀察報告"}

使用者資料：
{json.dumps(context, ensure_ascii=False, indent=2)}

請輸出 JSON，格式如下：

{{
  "report_title": "肌膚觀察報告",
  "period_summary": {{
    "headline": "一句話總結近期膚況",
    "description": "用自然語言說明整體狀況",
    "record_count": 0,
    "confidence_note": "資料充足度說明"
  }},
  "skin_stability": {{
    "score": 0,
    "level": "stable / slightly_fluctuating / fluctuating / insufficient_data",
    "explanation": "為什麼這樣判斷"
  }},
  "main_observations": [
    {{
      "title": "觀察重點標題",
      "description": "具體說明",
      "evidence": "根據哪些紀錄觀察到",
      "risk_level": "low / medium / high / unknown"
    }}
  ],
  "area_observations": [
    {{
      "area": "臉部區域",
      "observation": "該區域常見狀況",
      "suggested_tracking": "下一次可以怎麼觀察"
    }}
  ],
  "product_observations": [
    {{
      "product_name": "產品名稱",
      "observation": "使用期間的主觀紀錄關聯",
      "safe_note": "不代表產品造成該狀況"
    }}
  ],
  "possible_related_factors": [
    {{
      "factor": "可能相關因素，例如天氣、保養步驟、清潔強度、作息",
      "reasoning": "為什麼值得觀察",
      "confidence": "low / medium / high"
    }}
  ],
  "next_questions": [
    "下一輪最值得問使用者的一個問題"
  ],
  "next_actions": [
    {{
      "action_type": "continue_tracking / ask_follow_up / product_analysis / routine_review",
      "label": "前端按鈕文字",
      "description": "這個動作要做什麼"
    }}
  ],
  "compliance_note": "本報告根據使用者主觀膚況紀錄生成，僅供個人保養觀察與追蹤參考，不構成醫療診斷、治療建議或產品療效保證。"
}}
"""

    def extract_json(self, text: str) -> Optional[dict]:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None

        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            return None

    def fallback_report(self, context: dict) -> dict:
        return {
            "ok": True,
            "report": {
                "report_title": "肌膚觀察報告",
                "period_summary": {
                    "headline": "目前紀錄仍不足，需要再累積一些觀察。",
                    "description": "我已經看到一些膚況紀錄，但目前還不適合做太多推論。建議接下來持續記錄出現時間、部位、使用產品與感受強度。",
                    "record_count": context.get("record_count", 0),
                    "confidence_note": "資料量不足，僅能提供初步整理。"
                },
                "skin_stability": {
                    "score": None,
                    "level": "insufficient_data",
                    "explanation": "紀錄數不足，暫不評分。"
                },
                "main_observations": [],
                "area_observations": [],
                "product_observations": [],
                "possible_related_factors": [],
                "next_questions": [
                    "今天最明顯的膚況感受是偏乾、出油、悶黏、刺痛，還是痘痘粉刺？"
                ],
                "next_actions": [
                    {
                        "action_type": "continue_tracking",
                        "label": "繼續記錄",
                        "description": "累積更多膚況資料後再生成完整觀察。"
                    }
                ],
                "compliance_note": "本報告根據使用者主觀膚況紀錄生成，僅供個人保養觀察與追蹤參考，不構成醫療診斷、治療建議或產品療效保證。"
            }
        }