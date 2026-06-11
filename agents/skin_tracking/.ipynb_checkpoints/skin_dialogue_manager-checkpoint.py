import json
import re
from typing import Optional, List, Dict, Any

from models.taide_client import TaideClient
from agents.skin_tracking.tracking_agent import tracking_agent


VALID_FACE_AREAS = {
    "forehead", "nose", "left_cheek", "right_cheek",
    "chin", "eye_area", "mouth_area", "overall", "unknown"
}

VALID_CONDITIONS = {
    "dryness", "oiliness", "tightness", "redness_feeling",
    "roughness", "sticky_feeling", "stable", "acne",
    "comedone", "peeling", "itchiness", "stinging",
    "burning_feeling", "dullness", "dark_spot", "unknown"
}

CONDITION_ZH = {
    "dryness": "偏乾",
    "oiliness": "出油",
    "tightness": "緊繃",
    "redness_feeling": "泛紅",
    "roughness": "粗糙",
    "sticky_feeling": "悶黏／黏膩",
    "stable": "穩定",
    "acne": "痘痘",
    "comedone": "閉鎖性粉刺／粉刺",
    "peeling": "脫皮",
    "itchiness": "發癢",
    "stinging": "刺痛",
    "burning_feeling": "灼熱感",
    "dullness": "暗沉",
    "dark_spot": "斑點／色素沉澱",
    "unknown": "未明確判斷"
}

AREA_ZH = {
    "forehead": "額頭",
    "nose": "鼻子",
    "left_cheek": "左臉頰",
    "right_cheek": "右臉頰",
    "chin": "下巴",
    "eye_area": "眼周",
    "mouth_area": "嘴周",
    "overall": "整體臉部",
    "unknown": "整體臉部"
}


class SkinDialogueManager:
    """
    Skin Tracking 對話管理器。

    負責：
    1. 解析自然語言膚況
    2. 判斷紀錄是否足夠明確
    3. 決定是否追問
    4. 寫入正式紀錄
    5. 偵測商品需求，交給 Root Agent / Product Agent
    """

    def __init__(self, db, taide_client: Optional[TaideClient] = None):
        self.db = db
        self.taide = taide_client or TaideClient()

        # 簡易 session 記憶，測試版用。
        # 正式版之後可以改存 MongoDB。
        self.pending_records: Dict[str, Dict[str, Any]] = {}

    # -----------------------------
    # Public API
    # -----------------------------

    def handle_message(
        self,
        user_id: str,
        message: str,
        product_context: Optional[dict] = None
    ) -> dict:
        product_context = product_context or {
            "product_id": None,
            "product_name": None,
            "tracking_session_id": None
        }

        parsed = self.parse_message(message)
        quality = self.evaluate_record_quality(parsed)

        routing_hints = self.build_routing_hints(parsed)

        if quality["needs_follow_up"]:
            self.pending_records[user_id] = {
                "parsed": parsed,
                "quality": quality,
                "product_context": product_context
            }

            return {
                "ok": True,
                "action": "ask_follow_up",
                "parsed": parsed,
                "quality": quality,
                "routing_hints": routing_hints,
                "response": self.build_follow_up_response(parsed, quality)
            }

        record_results = self.write_confirmed_records(
            user_id=user_id,
            message=message,
            parsed=parsed,
            product_context=product_context
        )

        context_result = self.export_skin_context(user_id)

        return {
            "ok": True,
            "action": "record_confirmed",
            "parsed": parsed,
            "quality": quality,
            "routing_hints": routing_hints,
            "record_results": record_results,
            "context_result": context_result,
            "response": self.build_confirmed_response(
                parsed=parsed,
                context_result=context_result,
                routing_hints=routing_hints
            )
        }

    # -----------------------------
    # Parser
    # -----------------------------

    def parse_message(self, message: str) -> dict:
        prompt = f"""
你是藥妝平台的 Skin Tracking 語意解析器。
你只負責解析使用者描述，不要給醫療診斷，不要直接推薦商品。

請判斷：
1. 使用者是否在描述自己的膚況
2. 是否有商品需求
3. 需要紀錄哪些膚況 signals
4. 這筆紀錄是否需要追問才比較完整

重要規則：
- 沒有明確提到部位時，face_area 用 overall，不要猜左臉、右臉。
- 「黏、悶、流汗後不舒服」=> sticky_feeling
- 「出油、油光」=> oiliness
- 「痘痘、冒痘、長痘」=> acne
- 「粉刺、閉鎖性粉刺、閉口」=> comedone
- 「乾、脫皮」=> dryness 或 peeling
- 「刺刺的」=> stinging
- 可以輸出多筆 records。
- 商品需求只標記，不要推薦商品。
- 如果使用者同時說「想找洗面乳、乳液、精華、防曬」，product_need.has_product_need = true。
- 如果膚況很籠統，例如「皮膚怪怪的、不舒服、爛掉」，需要追問。
- 如果是痘痘／粉刺但完全沒有部位，face_area 可以先 overall，但可以追問主要部位。
- 如果有「最近、一直、突然」但沒說時間，可追問 duration。

可用 face_area：
forehead, nose, left_cheek, right_cheek, chin, eye_area, mouth_area, overall, unknown

可用 condition：
dryness, oiliness, tightness, redness_feeling, roughness, sticky_feeling, stable,
acne, comedone, peeling, itchiness, stinging, burning_feeling, dullness, dark_spot, unknown

使用者訊息：
{message}

只輸出 JSON：
{{
  "intent": "skin_tracking" 或 "skin_tracking_and_product_need" 或 "product_need" 或 "unknown",
  "records": [
    {{
      "face_area": "overall",
      "condition": "sticky_feeling",
      "severity": 3,
      "confidence": 0.8,
      "duration_text": null,
      "trigger_context": null,
      "note": "簡短摘要"
    }}
  ],
  "product_need": {{
    "has_product_need": true,
    "category": "cleanser",
    "goal": "依照目前膚況找更適合的清潔產品",
    "constraints": []
  }},
  "clarification": {{
    "need_clarification": false,
    "missing_fields": [],
    "question": null
  }}
}}
"""

        try:
            raw = self.taide.chat(
                [
                    {"role": "system", "content": "你只輸出合法 JSON。"},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=800,
                temperature=0.2
            )
            data = self.extract_json(raw)
            if not data:
                return self.fallback_parse(message)
            return self.normalize_parse_result(data, message)

        except Exception as e:
            print("\n⚠️ TAIDE 連線失敗，改用本地規則解析。")
            print(f"錯誤類型：{type(e).__name__}")
            return self.fallback_parse(message)

    def extract_json(self, text: str) -> Optional[dict]:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return None

        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            return None

    def fallback_parse(self, message: str) -> dict:
        records = []

        def add(condition: str, confidence: float = 0.7):
            records.append({
                "face_area": "overall",
                "condition": condition,
                "severity": 3,
                "confidence": confidence,
                "duration_text": None,
                "trigger_context": None,
                "note": message
            })

        if any(w in message for w in ["黏", "悶", "流汗", "濕黏"]):
            add("sticky_feeling", 0.75)

        if any(w in message for w in ["油", "出油", "油光"]):
            add("oiliness", 0.75)

        if any(w in message for w in ["痘", "冒痘", "長痘"]):
            add("acne", 0.75)

        if any(w in message for w in ["粉刺", "閉鎖", "閉口"]):
            add("comedone", 0.75)

        if any(w in message for w in ["乾", "乾燥"]):
            add("dryness", 0.7)

        if "脫皮" in message:
            add("peeling", 0.7)

        if any(w in message for w in ["刺", "刺痛", "刺刺"]):
            add("stinging", 0.7)

        if not records:
            records.append({
                "face_area": "overall",
                "condition": "unknown",
                "severity": 3,
                "confidence": 0.3,
                "duration_text": None,
                "trigger_context": None,
                "note": message
            })

        has_product_need = any(
            w in message
            for w in ["洗面乳", "潔面", "乳液", "精華", "防曬", "推薦", "想找", "想換"]
        )

        category = None
        if any(w in message for w in ["洗面乳", "潔面"]):
            category = "cleanser"
        elif "乳液" in message:
            category = "lotion"
        elif "精華" in message:
            category = "serum"
        elif "防曬" in message:
            category = "sunscreen"

        need_clarification = self.should_follow_up_by_rule(message, records)

        return {
            "intent": "skin_tracking_and_product_need" if has_product_need else "skin_tracking",
            "records": records,
            "product_need": {
                "has_product_need": has_product_need,
                "category": category,
                "goal": "依照目前膚況找更適合的產品" if has_product_need else None,
                "constraints": []
            },
            "clarification": {
                "need_clarification": need_clarification,
                "missing_fields": self.infer_missing_fields(message, records),
                "question": self.build_rule_follow_up_question(message, records)
            }
        }

    def normalize_parse_result(self, data: dict, message: str) -> dict:
        normalized_records = []

        for item in data.get("records", []):
            face_area = item.get("face_area") or "overall"
            condition = item.get("condition") or "unknown"

            if face_area not in VALID_FACE_AREAS or face_area == "unknown":
                face_area = "overall"

            if condition not in VALID_CONDITIONS:
                condition = "unknown"

            try:
                severity = int(item.get("severity", 3))
            except Exception:
                severity = 3

            try:
                confidence = float(item.get("confidence", 0.7))
            except Exception:
                confidence = 0.7

            normalized_records.append({
                "face_area": face_area,
                "condition": condition,
                "severity": max(1, min(severity, 5)),
                "confidence": max(0.0, min(confidence, 1.0)),
                "duration_text": item.get("duration_text"),
                "trigger_context": item.get("trigger_context"),
                "note": item.get("note") or message
            })

        if not normalized_records:
            return self.fallback_parse(message)

        product_need = data.get("product_need") or {
            "has_product_need": False,
            "category": None,
            "goal": None,
            "constraints": []
        }

        clarification = data.get("clarification") or {
            "need_clarification": False,
            "missing_fields": [],
            "question": None
        }

        return {
            "intent": data.get("intent", "skin_tracking"),
            "records": normalized_records,
            "product_need": product_need,
            "clarification": clarification
        }

    # -----------------------------
    # Quality Gate
    # -----------------------------

    def evaluate_record_quality(self, parsed: dict) -> dict:
        records = parsed.get("records", [])
        clarification = parsed.get("clarification", {})

        missing_fields = set(clarification.get("missing_fields", []) or [])

        valid_records = [
            r for r in records
            if r.get("condition") in VALID_CONDITIONS and r.get("condition") != "unknown"
        ]

        if not valid_records:
            return {
                "is_recordable": False,
                "confidence": 0.0,
                "needs_follow_up": True,
                "missing_fields": ["condition"],
                "write_mode": "draft",
                "follow_up_question": "我想先確認一下，你主要是覺得偏乾、出油、悶黏，還是有痘痘／粉刺的狀況？"
            }

        avg_confidence = sum(r.get("confidence", 0.7) for r in valid_records) / len(valid_records)

        # 對痘痘粉刺：部位跟時間很有價值，但不一定強制。
        has_acne_or_comedone = any(
            r["condition"] in ["acne", "comedone"]
            for r in valid_records
        )

        if has_acne_or_comedone:
            if all(r.get("face_area") == "overall" for r in valid_records):
                missing_fields.add("face_area")
            if not any(r.get("duration_text") for r in valid_records):
                missing_fields.add("duration")

        # 如果信心太低，要追問
        if avg_confidence < 0.55:
            missing_fields.add("confidence")

        needs_follow_up = bool(missing_fields)

        return {
            "is_recordable": True,
            "confidence": round(avg_confidence, 2),
            "needs_follow_up": needs_follow_up,
            "missing_fields": list(missing_fields),
            "write_mode": "draft" if needs_follow_up else "confirmed",
            "follow_up_question": self.build_quality_follow_up_question(list(missing_fields), valid_records)
        }

    def infer_missing_fields(self, message: str, records: List[dict]) -> List[str]:
        missing = []

        vague_words = ["怪怪", "不舒服", "爛", "差", "不穩"]
        if any(w in message for w in vague_words):
            missing.append("condition")

        has_acne_or_comedone = any(
            r["condition"] in ["acne", "comedone"]
            for r in records
        )

        if has_acne_or_comedone:
            if not any(w in message for w in ["額頭", "下巴", "臉頰", "鼻", "嘴周", "眼周", "整臉", "全臉"]):
                missing.append("face_area")

            if not any(w in message for w in ["今天", "昨天", "這週", "一週", "最近", "一直", "突然", "第"]):
                missing.append("duration")

        return missing

    def should_follow_up_by_rule(self, message: str, records: List[dict]) -> bool:
        return len(self.infer_missing_fields(message, records)) > 0

    def build_rule_follow_up_question(self, message: str, records: List[dict]) -> Optional[str]:
        missing = self.infer_missing_fields(message, records)
        return self.build_quality_follow_up_question(missing, records)

    def build_quality_follow_up_question(self, missing_fields: List[str], records: List[dict]) -> Optional[str]:
        if not missing_fields:
            return None

        if "condition" in missing_fields:
            return "我想先確認一下，你主要是覺得偏乾、出油、悶黏，還是痘痘／粉刺比較明顯？"

        if "face_area" in missing_fields and "duration" in missing_fields:
            return "我先抓到痘痘／粉刺的狀況。想再確認一下：主要長在哪些部位？大概是最近幾天才開始，還是本來就常常這樣？"

        if "face_area" in missing_fields:
            return "我先抓到痘痘／粉刺的狀況。想再確認一下：主要是額頭、下巴、臉頰，還是整臉都有？"

        if "duration" in missing_fields:
            return "我想再確認一下，這個狀況大概持續多久了？是今天突然，還是最近幾天／這一週都這樣？"

        if "confidence" in missing_fields:
            return "我有點不確定你想記錄的重點，可以再多描述一下最困擾你的膚況嗎？"

        return "我想再多確認一點，這樣紀錄會比較準。你可以補充主要部位或持續時間嗎？"

    # -----------------------------
    # Write / Export
    # -----------------------------

    def write_confirmed_records(
        self,
        user_id: str,
        message: str,
        parsed: dict,
        product_context: dict
    ) -> List[dict]:
        results = []

        for record in parsed.get("records", []):
            if record.get("condition") == "unknown":
                continue

            state = {
                "intent": "record_skin",
                "user_id": user_id,
                "face_map_input": {
                    "user_id": user_id,
                    "tracking_session_id": product_context.get("tracking_session_id"),
                    "face_area": record["face_area"],
                    "condition": record["condition"],
                    "severity": record["severity"],
                    "note": record.get("note") or message,
                    "raw_user_input": message,
                    "linked_product_id": product_context.get("product_id"),
                    "linked_product_name": product_context.get("product_name"),
                    "source": "chat",
                    "channel": "internal_test",
                    "environment": "test",
                    "confidence": record.get("confidence", 0.7),
                    "need_clarification": False,
                    "parser_version": "skin_dialogue_manager_v1",
                    "tags": ["chat_record"],
                    "metadata": {
                        "duration_text": record.get("duration_text"),
                        "trigger_context": record.get("trigger_context"),
                        "quality_checked": True
                    }
                }
            }

            results.append(tracking_agent(self.db, state))

        return results

    def export_skin_context(self, user_id: str) -> dict:
        return tracking_agent(
            self.db,
            {
                "intent": "export_skin_context",
                "user_id": user_id,
                "purpose": "skin_tracking_chat",
                "period_days": 30,
                "channel": "internal_test",
                "environment": "test"
            }
        )

    # -----------------------------
    # Product Observation
    # -----------------------------

    def parse_product_observation_intent(self, text: str) -> dict:
        normalized = text.strip().lower()

        no_words = ["", "無", "沒有", "不用", "先不用", "目前沒有", "不知道", "不確定", "no", "n"]
        if normalized in no_words:
            return {
                "intent": "no_product",
                "product_query": None,
                "should_show_product_picker": False
            }

        uncertain_words = ["忘記", "不知道名字", "不確定名字", "上次買的", "那瓶", "那個"]
        if any(w in text for w in uncertain_words):
            return {
                "intent": "select_existing_product",
                "product_query": None,
                "should_show_product_picker": True
            }

        return {
            "intent": "search_product",
            "product_query": text.strip(),
            "should_show_product_picker": False
        }

    def get_product_candidates(self, user_id: str) -> List[dict]:
        """
        測試版先回 mock。
        正式版之後改查：
        purchase_history / tracked_products / favorite_products / recent_viewed_products
        """
        return [
            {
                "product_id": "mock_001",
                "product_name": "最近購買的保濕精華",
                "brand": "Demo Brand",
                "source": "recent_purchase",
                "reason": "最近購買"
            },
            {
                "product_id": "mock_002",
                "product_name": "收藏的溫和洗面乳",
                "brand": "Demo Brand",
                "source": "favorite",
                "reason": "收藏商品"
            },
            {
                "product_id": "mock_003",
                "product_name": "追蹤中的A醇精華",
                "brand": "Demo Brand",
                "source": "tracked",
                "reason": "追蹤中"
            }
        ]

    def create_product_tracking(self, user_id: str, product: dict) -> dict:
        state = {
            "intent": "purchase_completed",
            "user_id": user_id,
            "product_usage_input": {
                "user_id": user_id,
                "product_id": product["product_id"],
                "product_name": product["product_name"],
                "usage_frequency": "user_reported",
                "status": "active",
                "source": "chat",
                "channel": "internal_test",
                "environment": "test"
            }
        }

        result = tracking_agent(self.db, state)

        return {
            "product_id": product["product_id"],
            "product_name": product["product_name"],
            "tracking_session_id": result["usage_result"]["tracking_session_id"]
        }

    # -----------------------------
    # Response
    # -----------------------------

    def build_routing_hints(self, parsed: dict) -> dict:
        product_need = parsed.get("product_need", {})
        secondary_intents = []

        if product_need.get("has_product_need"):
            secondary_intents.append("product_analysis")

        return {
            "primary_intent": "skin_tracking",
            "secondary_intents": secondary_intents,
            "product_need": product_need
        }

    def build_follow_up_response(self, parsed: dict, quality: dict) -> str:
        labels = self.format_record_labels(parsed.get("records", []))

        lines = []

        if labels:
            lines.append(f"我先抓到幾個膚況重點：{labels}。")
        else:
            lines.append("我有看到你的膚況描述，不過目前還不夠明確。")

        lines.append("這筆我先不急著正式寫入，補一點資訊後紀錄會比較準。")
        lines.append(quality["follow_up_question"])

        product_need = parsed.get("product_need", {})
        if product_need.get("has_product_need"):
            lines.append("另外你有提到想找產品，這部分我會交給商品分析流程處理，不會混在膚況紀錄裡亂判斷。")

        return "\n".join(lines)

    def build_confirmed_response(self, parsed: dict, context_result: dict, routing_hints: dict) -> str:
        labels = self.format_record_labels(parsed.get("records", []))

        lines = []
        lines.append(f"我幫你記下來了：{labels}。")
        lines.append("之後如果這些狀況反覆出現，我會一起看它的趨勢，而不是只看單次紀錄。")

        product_need = routing_hints.get("product_need", {})
        if product_need.get("has_product_need"):
            category = product_need.get("category") or "相關產品"
            goal = product_need.get("goal") or "依照目前膚況找更適合的選擇"

            lines.append("")
            lines.append(f"你也有提到想找產品，我會把需求整理成：{category}｜{goal}")
            lines.append("這個會交給 Product Analysis Agent 做商品篩選，Skin Tracking 這邊只保留膚況脈絡。")

        try:
            skin_context = context_result["context_result"]["skin_context"]
            count = skin_context["skin_records_summary"]["record_count"]
            frequent = skin_context["skin_records_summary"]["frequent_conditions"]

            lines.append("")
            lines.append(f"目前近 30 天已累積 {count} 筆膚況紀錄。")

            if frequent:
                readable = [CONDITION_ZH.get(x, x) for x in frequent]
                lines.append(f"目前比較常出現的是：{'、'.join(readable)}。")
        except Exception:
            pass

        return "\n".join(lines)

    def format_record_labels(self, records: List[dict]) -> str:
        labels = []

        for item in records:
            condition = item.get("condition")
            if condition == "unknown":
                continue

            area = AREA_ZH.get(item.get("face_area", "overall"), "整體臉部")
            condition_label = CONDITION_ZH.get(condition, condition)
            labels.append(f"{area}：{condition_label}")

        return "、".join(labels)