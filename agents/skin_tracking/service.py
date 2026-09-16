from __future__ import annotations

import os
from collections import Counter
from datetime import date as Date, timedelta

from agents.skin_tracking.session_store import SkinSessionStore
from agents.skin_tracking.tracking_agent import SkinTrackingAgent
from tools.agent.tracking.skin_report_tool import build_report


SKIN_TRIGGER = "cycle_skin_tracking"

TESTING_UNLOCK_ALL = (
    os.getenv(
        "BLINK_TESTING_UNLOCK_ALL",
        "",
    ).strip().lower()
    in {"1", "true", "yes", "on"}
)


class SkinTrackingService:
    """Root／HTTP 層唯一需要呼叫的 Skin Tracking facade。"""

    def __init__(self, agent: SkinTrackingAgent, sessions: SkinSessionStore):
        self.agent = agent
        self.sessions = sessions

    def send(self, user_id: str, session_id: str, message: str) -> dict:
        entry = self.sessions.get(session_id, user_id)
        if message == SKIN_TRIGGER:
            message = "開始記錄膚況"

        result = self.agent.handle(
            message,
            user_id=user_id,
            session=entry.state if entry else None,
        )

        data = {
            k: result[k]
            for k in ("records", "eligibility", "report", "operation")
            if k in result
        }
        response = {
            "reply": result["reply"],
            "quick_replies": result.get("quick_replies", []),
            "cards": result.get("cards", []),
            "stage": result["stage"],
            "done": result.get("done", False),
            "data": data or None,
        }
        if result.get("done"):
            self.sessions.delete(session_id, user_id)
        else:
            self.sessions.put(session_id, user_id, result["session"], response)
        return response

    def get_session(self, user_id: str, session_id: str) -> dict | None:
        entry = self.sessions.get(session_id, user_id)
        if not entry:
            return None
        return {"session_id": session_id, **entry.last_response}


class SkinRecordService:
    def __init__(self, store, llm=None):
        self.store = store
        self.llm = llm

    def list_records(self, user_id: str, date_from=None, date_to=None, issue=None, zone=None):
        records = self.store.query(user_id, date_from, date_to, issue, zone)
        return [self._with_status_defaults(record) for record in records]

    def update_record(self, user_id: str, record_id: str, fields: dict) -> bool:
        return self.store.update(user_id, record_id, fields)

    def delete_record(self, user_id: str, record_id: str) -> bool:
        return self.store.delete(user_id, record_id)

    def current_report(self, user_id: str, period_days: int = 14) -> dict:
        today = Date.today()
        eligibility = self.store.check_eligibility(user_id, today, min_days=5)
        records = [
            self._with_status_defaults(record)
            for record in self.store.query(
                user_id,
                str(today - timedelta(days=period_days - 1)),
                str(today),
            )
        ]
        if TESTING_UNLOCK_ALL and records:
            eligibility = {
                **eligibility,
                "eligible": True,
                "days_needed": 0,
            }
        if not records:
            return {"eligibility": eligibility, "report": None, "records": []}
        if not eligibility["eligible"]:
            # Records remain visible, but analysis stays locked until five consecutive days.
            return {"eligibility": eligibility, "report": None, "records": records}
        report = build_report(
            user_id=user_id,
            records=records,
            date_from=today - timedelta(days=period_days - 1),
            date_to=today,
            consecutive_days=eligibility["consecutive_days"],
            llm_client=self.llm if eligibility["eligible"] else None,
        )
        return {
            "eligibility": eligibility,
            "report": report.model_dump(mode="json"),
            "records": records,
        }

    def current_recommendations(
        self,
        user_id: str,
        period_days: int = 14,
        limit: int = 3,
    ) -> dict:
        today = Date.today()
        date_from = today - timedelta(days=period_days - 1)
        records = self.list_records(user_id, str(date_from), str(today))
        issue_options = {
            "acne": {
                "label": "痘痘／粉刺",
                "query": "臉部 痘痘 粉刺 溫和 清潔 保濕",
                "concerns": ["抗痘", "控油", "保濕"],
            },
            "dryness": {
                "label": "乾燥／脫皮",
                "query": "臉部 乾燥 脫皮 保濕 修護 溫和",
                "concerns": ["保濕", "修護", "舒敏"],
            },
            "redness": {
                "label": "泛紅",
                "query": "臉部 泛紅 舒緩 修護 保濕 低刺激",
                "concerns": ["舒敏", "修護", "保濕"],
            },
            "oiliness": {
                "label": "出油",
                "query": "臉部 出油 控油 清爽 保濕",
                "concerns": ["控油", "保濕"],
            },
            "itching": {
                "label": "搔癢／不適",
                "query": "臉部 搔癢 不適 舒緩 修護 低刺激",
                "concerns": ["舒敏", "修護"],
            },
            "dark_spot": {
                "label": "斑點／痘疤",
                "query": "臉部 痘疤 斑點 防曬 淡斑 保濕",
                "concerns": ["淡斑", "防曬", "保濕"],
            },
        }
        issue_scores = Counter()
        for record in records:
            issue = str(record.get("issue") or "")
            if issue not in issue_options:
                continue
            try:
                weight = max(1, int(record.get("severity") or 1))
            except (TypeError, ValueError):
                weight = 1
            issue_scores[issue] += weight

        if not issue_scores:
            return {
                "basis": "目前還沒有足夠明確的膚況類型可安全篩選商品。",
                "products": [],
                "excluded_ingredients": [],
                "message": "再補充症狀與部位後，商品候選會更準確。",
            }

        primary_issue = issue_scores.most_common(1)[0][0]
        option = issue_options[primary_issue]
        profile = {}
        try:
            if os.getenv("AUTH_STORAGE_BACKEND", "neo4j").strip().lower() == "postgres":
                from database.postgres.repositories.profile import (
                    postgres_profile_repository,
                )
                profile = postgres_profile_repository.get_profile(user_id) or {}
            else:
                from database.profile_repository import profile_repository
                profile = profile_repository.get_profile(user_id) or {}
        except Exception:
            profile = {}

        skin_type_map = {
            "油性肌": "oily",
            "乾性肌": "dry",
            "混合肌": "combination",
            "敏感肌": "sensitive",
            "中性肌": "normal",
        }
        skin_type = skin_type_map.get(
            str(profile.get("skinType") or ""),
            str(profile.get("skinType") or "unknown"),
        )
        if skin_type not in {"oily", "dry", "combination", "sensitive", "normal"}:
            skin_type = None

        excluded = [
            str(item).strip()
            for item in profile.get("allergens", [])
            if str(item).strip()
        ]
        wellness_status = str(profile.get("wellnessStatus") or "")
        wellness_exclusions = []
        if wellness_status in {"trying", "pregnant", "breastfeeding"}:
            wellness_exclusions = [
                "retinol",
                "retinal",
                "retinoid",
                "a醇",
                "a酸",
                "視黃醇",
                "維生素a酸",
            ]
        filter_terms = list(dict.fromkeys(excluded + wellness_exclusions))

        try:
            from agents.product.product_agent import product_search
            from tools.search.graph_search import graph_search

            candidates = product_search(option["query"], category=None, top_k=18)
            graph = graph_search(
                [product["id"] for product in candidates],
                user_skin_type=skin_type,
            )
        except Exception:
            return {
                "basis": f"近期紀錄以「{option['label']}」為主要關注。",
                "products": [],
                "excluded_ingredients": excluded,
                "message": "商品資料暫時無法讀取，稍後重新整理即可再試。",
            }

        graph_ingredients = {}
        for item in graph.get("ingredients", []):
            product_id = str(item.get("product_id") or "")
            name = str(item.get("ingredient_name_zh") or "").strip()
            if product_id and name:
                graph_ingredients.setdefault(product_id, []).append(name)

        def ingredient_names(product):
            names = []
            for item in product.get("ingredients_list") or []:
                if isinstance(item, dict):
                    value = (
                        item.get("name_zh")
                        or item.get("name")
                        or item.get("name_en")
                        or ""
                    )
                else:
                    value = item
                value = str(value).strip()
                if value:
                    names.append(value)
            names.extend(graph_ingredients.get(str(product.get("id") or ""), []))
            return list(dict.fromkeys(names))

        safe_candidates = []
        for product in candidates:
            names = ingredient_names(product)
            haystack = " ".join(names).casefold()
            if filter_terms and not names:
                continue
            if any(term.casefold() in haystack for term in filter_terms):
                continue
            safe_candidates.append((product, names))

        safe_candidates.sort(
            key=lambda pair: (
                0 if pair[0].get("is_partner") else 1,
                -float(pair[0].get("score") or 0),
            )
        )

        products = []
        for product, names in safe_candidates[:limit]:
            try:
                price = float(product.get("price") or 0)
                price = int(price) if price.is_integer() else price
            except (TypeError, ValueError):
                price = None
            reason = (
                f"近期紀錄以「{option['label']}」為主要關注，"
                f"因此列為{option['concerns'][0]}保養的候選。"
            )
            if names:
                reason += f"商品資料標示含{'、'.join(names[:2])}，使用前仍請查看完整標示。"
            products.append(
                {
                    "id": str(product.get("id") or ""),
                    "name": str(product.get("name") or ""),
                    "brand": str(product.get("brand") or ""),
                    "category": str(product.get("category") or ""),
                    "price": price,
                    "ingredients": names[:3],
                    "reason": reason,
                    "is_partner": bool(product.get("is_partner")),
                }
            )

        return {
            "basis": (
                f"依近 {period_days} 天的「{option['label']}」紀錄"
                + (f"與{profile.get('skinType')}設定" if profile.get("skinType") else "")
                + "篩選；商品排序不代表療效高低。"
            ),
            "products": products,
            "excluded_ingredients": excluded,
            "message": "" if products else "目前沒有通過個人條件篩選的商品候選。",
        }

    @staticmethod
    def _with_status_defaults(record: dict) -> dict:
        """Expose old records safely without mutating repository-owned objects."""
        normalized = dict(record)
        normalized["record_status"] = normalized.get("record_status") or "recorded"
        normalized["stability_source"] = normalized.get("stability_source")
        return normalized
