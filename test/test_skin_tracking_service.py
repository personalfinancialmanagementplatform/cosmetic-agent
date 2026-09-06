"""Skin Tracking facade/session tests; no Root, HTTP app, Neo4j or API required."""
from __future__ import annotations

import os
import sys
import uuid
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agents.skin_tracking.extraction import SkinExtractionResult
from agents.skin_tracking.service import SkinRecordService, SkinTrackingService
from agents.skin_tracking.session_store import SkinSessionStore
from agents.skin_tracking.tracking_agent import (
    SkinTrackingAgent,
    configure,
    reset_configuration,
    run,
)
from tools.agent.tracking.skin_record_tool import longest_recent_streak
from tools.agent.tracking.skin_extract_tool import extract_skin_drafts_from_message


class StubExtractor:
    def extract(self, message, *, today):
        record = {}
        if "開始記錄膚況" in message:
            record = {"intent": "create"}
        elif "下巴" in message:
            record = {"issue": "acne", "zone": "chin"}
        elif "3分" in message:
            record = {"severity": 3, "duration_days": 1}
        return SkinExtractionResult.model_validate({"records": [record]})


class FakeStore:
    def __init__(self):
        self.records = {}

    def create(self, user_id, record):
        record_id = str(uuid.uuid4())
        self.records[record_id] = {"record_id": record_id, "user_id": user_id, **record}
        return record_id

    def query(self, user_id, *_args, **_kwargs):
        return [r for r in self.records.values() if r["user_id"] == user_id]

    def update(self, user_id, record_id, fields):
        record = self.records.get(record_id)
        if not record or record["user_id"] != user_id:
            return False
        record.update(fields)
        return True

    def delete(self, user_id, record_id):
        record = self.records.get(record_id)
        if not record or record["user_id"] != user_id:
            return False
        del self.records[record_id]
        return True

    def check_eligibility(self, user_id, today=None, min_days=5):
        today = today or date.today()
        dates = [r["date"] for r in self.records.values() if r["user_id"] == user_id]
        streak, streak_dates = longest_recent_streak(dates, today)
        return {
            "eligible": streak >= min_days,
            "consecutive_days": streak,
            "days_needed": max(0, min_days - streak),
            "streak_dates": [str(d) for d in streak_dates],
        }


def test_session_continues_until_confirmed():
    store = FakeStore()
    service = SkinTrackingService(
        SkinTrackingAgent(StubExtractor(), store),
        SkinSessionStore(),
    )

    first = service.send("u1", "s1", "cycle_skin_tracking")
    assert first["stage"] == "skin_tracking_collect"

    second = service.send("u1", "s1", "下巴長痘痘")
    assert "嚴重" in second["reply"]

    third = service.send("u1", "s1", "3分，持續一天")
    assert "保養品" in third["reply"]

    confirm_card = service.send("u1", "s1", "沒有")
    assert confirm_card["stage"] == "skin_tracking_confirm"
    assert not store.records

    completed = service.send("u1", "s1", "確認")
    assert completed["done"] is True
    assert len(store.records) == 1
    assert service.get_session("u1", "s1") is None


def test_single_followup_keeps_all_multi_zone_drafts():
    class OneAnswerExtractor:
        def extract(self, _message, *, today):
            return SkinExtractionResult.model_validate(
                {"records": [{"severity": 4, "duration_days": 2}]}
            )

    drafts = [
        {"intent": "create", "issue": "acne", "zone": "chin"},
        {"intent": "create", "issue": "oiliness", "zone": "t_zone"},
    ]
    merged = extract_skin_drafts_from_message(OneAnswerExtractor(), drafts, "第一筆 4 分兩天")
    assert len(merged) == 2
    assert merged[0]["severity"] == 4
    assert merged[1]["issue"] == "oiliness"


def test_fixed_time_reply_advances_without_model_guessing():
    store = FakeStore()
    service = SkinTrackingService(
        SkinTrackingAgent(StubExtractor(), store),
        SkinSessionStore(),
    )

    service.send("u1", "time-buttons", "cycle_skin_tracking")
    severity_question = service.send("u1", "time-buttons", "下巴長痘痘")
    assert "嚴重" in severity_question["reply"]

    time_question = service.send("u1", "time-buttons", "3")
    assert "什麼時候" in time_question["reply"] or "持續多久" in time_question["reply"]

    product_question = service.send("u1", "time-buttons", "一週前開始")
    assert "保養品" in product_question["reply"]
    entry = service.sessions.get("time-buttons", "u1")
    assert entry is not None
    assert entry.state["drafts"][0]["duration_days"] == 7


def test_fixed_zone_buttons_expand_multi_select_without_model_guessing():
    class ZoneButtonExtractor:
        def __init__(self):
            self.messages = []

        def extract(self, message, *, today):
            self.messages.append(message)
            record = (
                {"intent": "create", "issue": "acne"}
                if message == "痘痘"
                else {}
            )
            return SkinExtractionResult.model_validate({"records": [record]})

    extractor = ZoneButtonExtractor()
    service = SkinTrackingService(
        SkinTrackingAgent(extractor, FakeStore()),
        SkinSessionStore(),
    )

    service.send("u1", "zone-buttons", "cycle_skin_tracking")
    zone_question = service.send("u1", "zone-buttons", "痘痘")
    assert "部位" in zone_question["reply"]

    selected = service.send(
        "u1",
        "zone-buttons",
        "T字部位（額頭、鼻子）、左臉頰區（含左眼周）",
    )
    entry = service.sessions.get("zone-buttons", "u1")
    assert entry is not None
    assert [
        draft["zone"]
        for draft in entry.state["drafts"]
    ] == ["t_zone", "left_cheek"]
    assert all(
        "T字部位" not in message
        for message in extractor.messages
    )


def test_explicit_configuration():
    reset_configuration()
    try:
        run("開始記錄膚況", user_id="u1")
        raise AssertionError("unconfigured run must fail")
    except RuntimeError as exc:
        assert "configure" in str(exc)

    configure(StubExtractor(), FakeStore())
    result = run("開始記錄膚況", user_id="u1")
    assert result["stage"] == "skin_tracking_collect"
    reset_configuration()


def test_current_report_stays_locked_before_five_consecutive_days():
    store = FakeStore()
    store.create(
        "u1",
        {
            "date": date.today(),
            "issue": "acne",
            "severity": 2,
            "zone": "chin",
            "products": [],
        },
    )

    result = SkinRecordService(store).current_report("u1")

    assert result["eligibility"]["eligible"] is False
    assert result["eligibility"]["days_needed"] == 4
    assert result["report"] is None
    assert len(result["records"]) == 1


if __name__ == "__main__":
    test_session_continues_until_confirmed()
    test_single_followup_keeps_all_multi_zone_drafts()
    test_explicit_configuration()
    test_current_report_stays_locked_before_five_consecutive_days()
    print("SkinTrackingService tests passed")
