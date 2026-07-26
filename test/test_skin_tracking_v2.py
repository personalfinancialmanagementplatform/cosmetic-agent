
"""
離線測試：不需 Neo4j / TAIDE。
FakeStore = in-memory 版 SkinRecordStore；FakeLLM = 依訊息回固定 JSON。
執行：python test/test_skin_tracking_v2.py（在專案根目錄）
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import uuid
from datetime import date, timedelta

from agents.skin_tracking.tracking_agent import SkinTrackingAgent
from tools.agent.tracking.skin_record_tool import longest_recent_streak


class FakeStore:
    def __init__(self):
        self.records = {}

    def create(self, user_id, rec):
        rid = str(uuid.uuid4())
        self.records[rid] = {"record_id": rid, "user_id": user_id, **rec}
        return rid

    def query(self, user_id, date_from=None, date_to=None, issue=None, zone=None):
        out = [r for r in self.records.values() if r["user_id"] == user_id]
        if date_from: out = [r for r in out if str(r["date"]) >= date_from]
        if date_to:   out = [r for r in out if str(r["date"]) <= date_to]
        return sorted(out, key=lambda r: str(r["date"]), reverse=True)

    def update(self, user_id, record_id, fields):
        if record_id in self.records:
            self.records[record_id].update(fields); return True
        return False

    def delete(self, user_id, record_id):
        return self.records.pop(record_id, None) is not None

    def check_eligibility(self, user_id, today=None, min_days=5):
        today = today or date.today()
        dates = sorted({r["date"] for r in self.records.values() if r["user_id"] == user_id})
        streak, sd = longest_recent_streak(list(dates), today)
        return {"eligible": streak >= min_days, "consecutive_days": streak,
                "days_needed": max(0, min_days - streak),
                "streak_dates": [str(d) for d in sd]}


class FakeLLM:
    def chat(self, messages, **kw):
        prompt = messages[-1]["content"]
        msg = prompt.split("訊息：")[-1]
        if "統計" in prompt:
            return "這五天你的T字部位痘痘狀況整體改善中，繼續保持。"
        if "一直長痘痘" in msg:
            return '{"intent":"create","issue":"acne"}'
        if "額頭跟鼻子" in msg:
            return '{"zone":"t_zone"}'
        if "3分" in msg and "禮拜" in msg:
            return '{"severity":3,"duration_days":7}'
        if "改成4分" in msg:
            return '{"intent":"update","severity":4}'
        if "分析表" in msg:
            return '{"intent":"report"}'
        if "看我的紀錄" in msg:
            return '{"intent":"query"}'
        return "{}"


def test_full_create_flow():
    agent = SkinTrackingAgent(FakeLLM(), FakeStore())
    r = agent.handle("我最近皮膚一直長痘痘", "u1")
    assert "部位" in r["reply"] and not r["done"], r
    r = agent.handle("額頭跟鼻子", "u1", r["session"])
    assert "嚴重程度" in r["reply"], r
    r = agent.handle("3分 一個禮拜了", "u1", r["session"])
    assert "保養品" in r["reply"], r
    r = agent.handle("沒有", "u1", r["session"])
    assert "確認" in r["reply"] and r["stage"] == "skin_tracking_confirm", r
    r = agent.handle("確認", "u1", r["session"])
    assert r["done"] and "記錄好了" in r["reply"] and "連續記錄 1 天" in r["reply"], r
    print("✅ create slot-filling 全流程")


def test_cancel():
    agent = SkinTrackingAgent(FakeLLM(), FakeStore())
    r = agent.handle("我最近皮膚一直長痘痘", "u1")
    r = agent.handle("算了", "u1", r["session"])
    assert r["done"], r
    print("✅ 取消")


def test_report_gate_and_generation():
    store = FakeStore()
    agent = SkinTrackingAgent(FakeLLM(), store)
    # 只有 3 天 → 擋下
    for i in range(3):
        store.create("u1", {"date": date.today() - timedelta(days=i), "issue": "acne",
                            "severity": 3, "zone": "t_zone", "products": []})
    r = agent.handle("我要看膚況分析表", "u1")
    assert r["done"] and "再記 2 天" in r["reply"], r
    # 補到 5 天 → 產出
    for i in (3, 4):
        store.create("u1", {"date": date.today() - timedelta(days=i), "issue": "acne",
                            "severity": 5 - i, "zone": "t_zone", "products": []})
    r = agent.handle("我要看膚況分析表", "u1")
    assert "膚況分析表" in r["reply"] and "report" in r, r
    assert "T字部位" in r["reply"]
    assert "非醫療診斷" in r["reply"]
    print("✅ 連續5天門檻 + 報表產出")


def test_query_update_delete():
    store = FakeStore()
    agent = SkinTrackingAgent(FakeLLM(), store)
    for i in range(2):
        store.create("u1", {"date": date.today() - timedelta(days=i), "issue": "acne",
                            "severity": 3, "zone": "t_zone", "products": []})
    r = agent.handle("看我的紀錄", "u1")
    assert "1." in r["reply"] and "2." in r["reply"] and not r["done"], r
    # 修改第2筆
    r2 = agent.handle("第2筆改成4分", "u1", r["session"])
    assert "確認" in r2["reply"], r2
    r3 = agent.handle("確認", "u1", r2["session"])
    assert r3["done"] and "已更新" in r3["reply"], r3
    assert any(rec["severity"] == 4 for rec in store.records.values())
    # 刪除
    r = agent.handle("看我的紀錄", "u1")
    r2 = agent.handle("刪掉第1筆", "u1", r["session"])
    assert "刪除" in r2["reply"], r2
    r3 = agent.handle("確認", "u1", r2["session"])
    assert r3["done"] and len(store.records) == 1, r3
    print("✅ 查詢/修改/刪除（第N筆）")


def test_initial_draft_from_root():
    agent = SkinTrackingAgent(FakeLLM(), FakeStore())
    # root 已抽到 issue=acne → 不重問問題類型，直接問部位
    r = agent.handle("開始記錄膚況", "u1", initial_draft={"issue": "acne", "note": "最近一直長痘痘"})
    assert "部位" in r["reply"], r
    print("✅ root initial_draft 交棒")


def test_streak_edge_cases():
    today = date(2026, 7, 22)
    mk = lambda *ds: [date(2026, 7, x) for x in ds]
    assert longest_recent_streak(mk(18, 19, 20, 21, 22), today)[0] == 5
    assert longest_recent_streak(mk(15, 16, 20, 21, 22), today)[0] == 3
    assert longest_recent_streak(mk(15, 16, 17, 18, 19), today)[0] == 0  # 斷了
    assert longest_recent_streak(mk(21), today)[0] == 1                  # 昨天算進行中
    assert longest_recent_streak([], today) == (0, [])
    print("✅ 連續天數邊界")


if __name__ == "__main__":
    test_full_create_flow()
    test_cancel()
    test_report_gate_and_generation()
    test_query_update_delete()
    test_initial_draft_from_root()
    test_streak_edge_cases()
    print("\n🎉 ALL TESTS PASSED")