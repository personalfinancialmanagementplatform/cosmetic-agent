import json
from datetime import datetime
from typing import Optional
from agents.skin_tracking.prompts import SKIN_SESSION_SYSTEM_PROMPT


CONCERN_ZH = {
    "acne": "痘痘／粉刺",
    "dryness": "乾燥",
    "oiliness": "出油",
    "sensitivity": "敏感",
    "peeling": "脫皮",
    "itchiness": "搔癢",
    "pores": "毛孔明顯",
    "dullness": "暗沉",
    "dark_spots": "斑點／痘疤",
}

AREA_ZH = {
    "forehead": "額頭",
    "left_cheek": "左臉頰",
    "right_cheek": "右臉頰",
    "cheeks": "兩頰",
    "chin": "下巴",
    "nose": "鼻子",
    "jawline": "下顎線",
    "around_mouth": "嘴周",
    "around_eyes": "眼周",
    "full_face": "全臉",
}

SYMPTOM_ZH = {
    "redness": "泛紅",
    "pain": "疼痛",
    "stinging": "刺痛",
    "burning": "灼熱",
    "swelling": "腫脹",
}

EVENT_TYPE_ZH = {
    "skin_log": "膚況紀錄",
    "product_usage": "產品使用紀錄",
    "product_reaction": "產品使用後反應紀錄",
    "product_review": "產品心得紀錄",
}


class SkinSessionTool:
    def __init__(self, llm_client):
        self.llm_client = llm_client

    def run(self, user_message: str, session_state: dict) -> dict:
    
        print("\n====================")
        print("USER MESSAGE =", repr(user_message))
        print("CURRENT STATUS =", session_state.get("status"))
        print("====================")
    
        today = datetime.now().strftime("%Y-%m-%d")
        self._ensure_state_schema(session_state, today)

        action_result = self._handle_explicit_action(user_message, session_state)
        if action_result:
            return action_result

        user_prompt = self._build_extraction_prompt(
            today=today,
            user_message=user_message,
            session_state=session_state,
        )

        result = self.llm_client.call_json(
            system_prompt=SKIN_SESSION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            temperature=0.0,
            max_tokens=600,
        )

        print("\n========== RAW RESULT ==========")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print("================================\n")

        session_state["conversation"].append({
            "role": "user",
            "content": user_message,
        })

        extracted = result.get("extracted", {})
        extracted = self._normalize_extracted(extracted)
        self._merge_extracted(session_state, extracted)

        missing_fields = self._check_missing_fields(session_state["draft"])
        completion_score = self._calculate_completion_score(missing_fields)
        ready_to_confirm = completion_score >= 1.0

        session_state["missing_fields"] = missing_fields
        session_state["confidence_score"] = completion_score
        session_state["ready_to_confirm"] = ready_to_confirm
        session_state["status"] = "ready_to_confirm" if ready_to_confirm else "collecting"

        if ready_to_confirm:
        
            reply = self._build_confirmation_reply(session_state["draft"])
        
        else:
        
            llm_reply = result.get("next_reply")
        
            if llm_reply:
        
                reply = llm_reply
        
            else:
        
                reply = self._build_followup_reply(
        
                    missing_fields,
        
                    session_state["draft"]
        
                )

        session_state["conversation"].append({
            "role": "assistant",
            "content": reply,
        })

        return {
            "reply": reply,
            "session_state": session_state,
            "raw_llm_result": result,
        }

    def _ensure_state_schema(self, session_state: dict, today: str):
        session_state.setdefault("conversation", [])

        if not session_state.get("draft") or "concerns" not in session_state["draft"]:
            session_state["draft"] = {
                "record_date": today,
                "event_type": None,
                "concerns": [],
                "products": [],
                "lifestyle_factors": [],
                "relation": None,
            }

        draft = session_state["draft"]
        draft.setdefault("record_date", today)
        draft.setdefault("event_type", None)
        draft.setdefault("concerns", [])
        draft.setdefault("products", [])
        draft.setdefault("lifestyle_factors", [])
        draft.setdefault("relation", None)

        session_state.setdefault("status", "collecting")
        session_state.setdefault("should_write_log", False)

    def _handle_explicit_action(
        self,
        user_message: str,
        session_state: dict
    ) -> Optional[dict]:
    
        message = user_message.strip()
    
        if message == "/confirm":
    
            if session_state.get("status") != "ready_to_confirm":
                return self._return_without_llm(
                    user_message,
                    "目前沒有可確認的紀錄。",
                    session_state,
                    "invalid_confirm"
                )
    
            session_state["status"] = "confirmed"
            session_state["should_write_log"] = True
    
            return self._return_without_llm(
                user_message,
                "好的，我已確認這筆紀錄。",
                session_state,
                "confirm_record"
            )
    
        if message == "/reject":
    
            if session_state.get("status") != "ready_to_confirm":
                return self._return_without_llm(
                    user_message,
                    "目前沒有可修改的紀錄。",
                    session_state,
                    "invalid_reject"
                )
    
            session_state["status"] = "collecting"
            session_state["should_write_log"] = False
    
            return self._return_without_llm(
                user_message,
                "請告訴我哪裡需要修改。",
                session_state,
                "reject_record"
            )
    
        return None

    def _return_without_llm(self, user_message: str, reply: str, session_state: dict, intent: str) -> dict:
        session_state["conversation"].append({
            "role": "user",
            "content": user_message,
        })
        session_state["conversation"].append({
            "role": "assistant",
            "content": reply,
        })
        return {
            "reply": reply,
            "session_state": session_state,
            "raw_llm_result": {
                "intent": intent,
                "source": "explicit_action",
            },
        }

    def _build_extraction_prompt(self, today: str, user_message: str, session_state: dict) -> str:
        print("PROMPT VERSION = 2026-06-19-v3")
        return f"""
你是「膚況與產品使用紀錄資料抽取器」，不是聊天機器人。

任務：
根據使用者最新訊息，抽取新增或修正的紀錄資料。
你必須同時判斷：
1. 使用者是否在記錄膚況
2. 使用者是否在記錄產品使用
3. 使用者是否在記錄使用產品後的膚況反應
4. 使用者是否在記錄產品心得

今天日期：
{today}

目前 draft：
{json.dumps(session_state.get("draft", {}), ensure_ascii=False)}

目前 conversation：
{json.dumps(session_state.get("conversation", []), ensure_ascii=False)}

使用者最新訊息：
{user_message}

event_type 可用值：
-event_type 必須輸出，不能為 null。

- skin_log：句子只有膚況
- product_usage： 如果句子只有產品使用狀態，只是在記錄：* 開始用* 正在用* 停用* 用過，沒有提使用感受。沒有提膚況變化。event_type 是 product_usage

- product_reaction：只有當使用者明確表示「使用產品後出現新的膚況不好的皮膚上問題（結果）」時，才是 product_reaction。例如：用了某產品後脫皮、泛紅、長痘、刺痛、癢、灼熱、出油。

- product_review：如果使用者描述的是產品使用感受（當下），例如：黏、清爽、不悶、厚重、吸收很快、保濕不夠、無感、很好推開、不會刺痛,且沒有明確說「用了之後出現膚況變化」,event_type 必須是 product_review，不是 product_reaction。

-如果reaction 和 review 分別界線模糊請選擇信心度高的答案
判斷規則：
- 如果句子同時有產品和膚況反應，event_type 必須是 product_reaction
-
- 如果句子主要是在說產品心得，event_type 是 product_review


concern 可用值：
- acne：痘痘、長痘、冒痘、粉刺、閉鎖粉刺
- dryness：乾燥、乾、緊繃
- oiliness：出油、油光、很油
- sensitivity：敏感、刺痛、灼熱、不舒服
- peeling：脫皮、起皮
- itchiness：癢
- pores：毛孔粗大、毛孔明顯
- dullness：暗沉、氣色差
- dark_spots：斑點、痘疤、色素沉澱
- unknown：無法判斷

areas 可用值：
- forehead：額頭
- left_cheek：左臉頰、左臉
- right_cheek：右臉頰、右臉
- cheeks：兩頰、臉頰
- chin：下巴
- nose：鼻子、鼻翼
- jawline：下顎線、下顎、臉緣
- around_mouth：嘴巴周圍、嘴周
- around_eyes：眼周、眼下
- full_face：全臉、整張臉

severity：
只有使用者明確說 1分、2分、3分、4分、5分，才可填 1~5。
如果使用者沒有明確說分數，必須填 null。
不可以根據「有點紅」、「脫皮」、「很嚴重」自行推測分數。

duration：
抽取今天、昨天、兩天、三天、一週、兩週、一個月、最近幾天等描述。
請保留中文，例如「兩天」，不要輸出 "2 days"。
不要把對話輪數當成天數。

symptoms 可用值：
redness, pain, stinging, burning, swelling

products 欄位規則：
如果使用者提到產品、保養品、精華、乳液、面霜、A醇、美白保養品、防曬、酸類、化妝水等，請放進 products。

product 格式：
{{
  "name": null,
  "source": "platform | user_entered | unknown",
  "usage_status": "started | using | stopped | used | unknown",
  "relation_to_skin": "after_use | before_use | unrelated | unknown",
  "review": null
}}

product 欄位說明：
- name：只能填使用者最新訊息或 draft 中明確存在的產品名稱，不可使用本提示中的文字當產品名稱
- source：如果只是使用者自己輸入，填 user_entered
- usage_status：
  - started：今天開始用、剛開始用
  - using：最近在用、正在用
  - stopped：停用、不用了
  - used：擦了、用了
  - unknown：無法判斷
- relation_to_skin：
  - after_use：用了產品後出現膚況反應
  - before_use：使用前狀況
  - unrelated：只是單純提到產品，沒有膚況關係
  - unknown：無法判斷
- review：只能填使用者明確提到的產品心得，不可自行產生

relation 欄位：
如果 event_type 是 product_reaction，請填：
{{
  "type": "after_product_use",
  "confidence": "high | medium | low"
}}

規則：
- 使用者只回答「3分」、「兩天」、「左臉頰」、「有點刺痛」時，要視為補充目前 draft 中同一筆紀錄。
- 沒有提到的欄位請填 null 或空陣列，不要猜。
- 只回傳 JSON，不要 markdown，不要解釋。
- concerns 一定要是陣列。
- products 一定要是陣列。
- 你主要負責資料抽取。
- 你可以產生 next_reply，但只能用於「資料尚未完整時的自然追問」。
- next_reply 只能追問一個缺失資訊，例如 duration、severity、area、product_name。
- next_reply 不可以說資料已儲存。
- next_reply 不可以說資料已確認。
- next_reply 不可以叫使用者輸入 /confirm、/reject、/edit、/help。
- 你不負責真正存檔，存檔由系統程式在使用者確認後執行。
- 不要回傳 ready_to_confirm 或 confidence_score。
- 不要自行判斷資料是否已完成。

{{
  "intent": "record_skin_session",
  "extracted": {{
    "record_date": null,
    "event_type": null,
    "concerns": [
      {{
        "concern": null,
        "areas": [],
        "severity": null,
        "duration": null,
        "symptoms": [],
        "description": null
      }}
    ],
    "products": [],
    "lifestyle_factors": [],
    "relation": null
  }},
  "next_reply": null
}}
"""

    def _normalize_extracted(self, extracted: dict) -> dict:
        concerns = extracted.get("concerns", []) or []

        for item in concerns:
            symptoms = item.get("symptoms") or []
            if isinstance(symptoms, str):
                symptoms = [symptoms]

            symptoms = [s for s in symptoms if s not in [None, "", "unknown"]]

            concern = item.get("concern")
            if isinstance(concern, str):
                parts = [
                    p.strip()
                    for p in concern.replace("/", "|").replace(",", "|").split("|")
                ]
                main_concern = None

                for p in parts:
                    if p in CONCERN_ZH and main_concern is None:
                        main_concern = p
                    elif p in SYMPTOM_ZH and p not in symptoms:
                        symptoms.append(p)

                if main_concern:
                    item["concern"] = main_concern

            item["symptoms"] = symptoms
            
            duration_map = {
                "today": "今天",
                "yesterday": "昨天",
                "1 day": "一天",
                "one day": "一天",
                "2 days": "兩天",
                "two days": "兩天",
                "3 days": "三天",
                "three days": "三天",
                "1 week": "一週",
                "one week": "一週",
                "2 weeks": "兩週",
                "two weeks": "兩週",
                "1 month": "一個月",
                "one month": "一個月",
                "over a month": "一個多月",
                "more than a month": "一個多月",
            }
            
            duration = item.get("duration")
            
            if isinstance(duration, str):
                normalized_duration = duration_map.get(duration.strip().lower())
            
                if normalized_duration:
                    item["duration"] = normalized_duration

            if item.get("severity") is not None:
                try:
                    item["severity"] = int(item["severity"])
                except Exception:
                    item["severity"] = None

            areas = item.get("areas") or []
            cleaned_areas = []
            
            for area in areas:
            
                if area in [None, "", "unknown"]:
                    continue
            
                if area not in cleaned_areas:
                    cleaned_areas.append(area)
            
            item["areas"] = cleaned_areas

        products = extracted.get("products", []) or []
        cleaned_products = []
        for product in products:
            if not isinstance(product, dict):
                continue
            name = product.get("name")
            if not name:
                continue
            cleaned_products.append({
                "name": name,
                "source": product.get("source") or "user_entered",
                "usage_status": product.get("usage_status") or "unknown",
                "relation_to_skin": product.get("relation_to_skin") or "unknown",
                "review": product.get("review"),
            })

        extracted["concerns"] = concerns
        extracted["products"] = cleaned_products
        extracted.setdefault("event_type", None)
        extracted.setdefault("lifestyle_factors", [])
        extracted.setdefault("relation", None)

        return extracted

    def _merge_extracted(self, session_state: dict, extracted: dict):
        draft = session_state["draft"]

        if extracted.get("record_date"):
            draft["record_date"] = extracted["record_date"]

        if extracted.get("event_type"):
            draft["event_type"] = extracted["event_type"]

        if extracted.get("relation"):
            draft["relation"] = extracted["relation"]

        for item in extracted.get("concerns", []) or []:
            if not self._has_any_meaningful_field(item):
                continue

            target = self._select_target_concern(draft, item)

            concern = item.get("concern")
            areas = item.get("areas") or []
            severity = item.get("severity")
            duration = item.get("duration")
            symptoms = item.get("symptoms") or []
            description = item.get("description")

            if concern and concern != "unknown":
                target["concern"] = concern

            for area in areas:
                if area and area != "unknown" and area not in target["areas"]:
                    target["areas"].append(area)

            if severity is not None:
                target["severity"] = severity

            if duration:
                target["duration"] = duration

            for symptom in symptoms:
                if symptom and symptom not in target["symptoms"]:
                    target["symptoms"].append(symptom)

            if description:
                target["description"] = description

        for product in extracted.get("products", []) or []:
            self._merge_product(draft, product)

        for factor in extracted.get("lifestyle_factors", []) or []:
            if factor not in draft.setdefault("lifestyle_factors", []):
                draft["lifestyle_factors"].append(factor)

    def _merge_product(self, draft: dict, product: dict):
        products = draft.setdefault("products", [])
        name = product.get("name")

        if not name:
            return

        for existing in products:
            if existing.get("name") == name:
                existing.update({
                    k: v
                    for k, v in product.items()
                    if v not in [None, "", "unknown"]
                })
                return

        products.append(product)

    def _has_any_meaningful_field(self, item: dict) -> bool:
        return any([
            item.get("concern") not in [None, "", "unknown"],
            bool(item.get("areas")),
            item.get("severity") is not None,
            bool(item.get("duration")),
            bool(item.get("symptoms")),
            bool(item.get("description")),
        ])

    def _select_target_concern(self, draft: dict, item: dict) -> dict:
        concerns = draft.setdefault("concerns", [])
        new_concern = item.get("concern")
        new_areas = set(item.get("areas") or [])

        for existing in concerns:
            same_concern = new_concern and existing.get("concern") == new_concern
            overlap_area = new_areas and bool(
                new_areas.intersection(set(existing.get("areas", [])))
            )

            if same_concern or overlap_area:
                return existing

        target = {
            "concern": None,
            "areas": [],
            "severity": None,
            "duration": None,
            "symptoms": [],
            "description": None,
        }
        concerns.append(target)
        return target

    def _check_missing_fields(self, draft: dict) -> list:
        event_type = draft.get("event_type")
        concerns = draft.get("concerns", [])
        products = draft.get("products", [])
        missing = []

        if not event_type:
            missing.append("event_type")

        if event_type in [None, "skin_log", "product_reaction"]:
            if not concerns:
                return ["concern", "area", "duration", "severity"]

            c = concerns[0]
            if not c.get("concern"):
                missing.append("concern")
            if not c.get("areas"):
                missing.append("area")
            if not c.get("duration"):
                missing.append("duration")
            if c.get("severity") is None:
                missing.append("severity")

        if event_type in ["product_usage", "product_reaction", "product_review"]:
            if not products or not products[0].get("name"):
                missing.append("product_name")

        return missing

    def _calculate_completion_score(self, missing_fields: list) -> float:
        total = 5
        filled = total - len(missing_fields)
        return round(max(filled, 0) / total, 2)

    def _build_followup_reply(self, missing_fields: list, draft: dict) -> str:
        event_type = draft.get("event_type")

        if "event_type" in missing_fields:
            return "我想先確認一下，你是想記錄單純膚況、產品使用、產品使用後反應，還是產品心得呢？"

        if "product_name" in missing_fields:
            return "你剛剛提到的產品名稱是什麼呢？如果不是平台上的商品，也可以先用你自己的名稱記錄。"

        if "duration" in missing_fields:
            if event_type == "product_reaction":
                return "這個反應是擦完多久後出現或已經持續多久了呢？例如當天、隔天、兩天，或一週左右。"
            return "這個狀況大概持續多久了呢？例如今天才開始、兩天、或一週左右。"

        if "severity" in missing_fields:
            return "如果用 1～5 分表示嚴重程度，你覺得比較接近幾分？1 是幾乎不明顯，5 是非常嚴重。"

        if "area" in missing_fields:
            return "這個狀況主要出現在臉的哪個部位呢？例如下巴、臉頰、額頭或鼻子。"

        if "concern" in missing_fields:
            return "你目前最主要想記錄的是痘痘、乾燥、脫皮、出油、敏感，還是其他膚況呢？"

        return "我再確認一下，這筆紀錄還有其他需要補充的地方嗎？"

    def _build_confirmation_reply(self, draft: dict) -> str:
        event_type = draft.get("event_type")
        event_type_text = EVENT_TYPE_ZH.get(event_type, "膚況紀錄")

        c = draft.get("concerns", [{}])[0] if draft.get("concerns") else {}
        products = draft.get("products", [])

        area_text = "、".join([
            AREA_ZH.get(a, a)
            for a in c.get("areas", [])
        ]) or "未填"

        symptom_text = (
            "、".join([
                SYMPTOM_ZH.get(s, s)
                for s in c.get("symptoms", [])
            ])
            if c.get("symptoms")
            else "無特別補充"
        )

        concern_text = CONCERN_ZH.get(c.get("concern"), c.get("concern") or "未填")
        product_text = "、".join([p.get("name") for p in products if p.get("name")]) or "未填"

        lines = [
            f"我先幫你整理成這筆{event_type_text}：",
            f"日期：{draft.get('record_date')}",
        ]

        if event_type in ["product_usage", "product_reaction", "product_review"]:
            lines.append(f"產品：{product_text}")

        if event_type in ["skin_log", "product_reaction", None]:
            lines.extend([
                f"問題：{concern_text}",
                f"部位：{area_text}",
                f"嚴重程度：{c.get('severity')}/5",
                f"持續時間：{c.get('duration')}",
                f"伴隨狀況：{symptom_text}",
            ])

        if event_type == "product_review" and products:
            review = products[0].get("review") or "未填"
            lines.append(f"使用心得：{review}")

        lines.append("")
        lines.append("這樣紀錄正確嗎？請點擊「確認紀錄」或「修改內容」。測試時請輸入 /confirm 或 /reject。")

        return "\n".join(lines)
