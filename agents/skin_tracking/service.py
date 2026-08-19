from __future__ import annotations

from datetime import date as Date, timedelta

from agents.skin_tracking.session_store import SkinSessionStore
from agents.skin_tracking.tracking_agent import SkinTrackingAgent
from tools.agent.tracking.skin_report_tool import build_report


SKIN_TRIGGER = "cycle_skin_tracking"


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

    @staticmethod
    def _with_status_defaults(record: dict) -> dict:
        """Expose old records safely without mutating repository-owned objects."""
        normalized = dict(record)
        normalized["record_status"] = normalized.get("record_status") or "recorded"
        normalized["stability_source"] = normalized.get("stability_source")
        return normalized
