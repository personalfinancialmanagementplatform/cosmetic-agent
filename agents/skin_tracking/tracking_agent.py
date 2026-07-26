"""
Skin Tracking Agent v2 — 純 LLM / 狀態機版

呼叫獨立 Tool:
  - skin_extract_tool.py 進行訊息的 JSON 資訊擷取與草稿合併。
  - skin_save_tool.py 進行 Neo4j 資料庫寫入與連勝/報表資格檢查。

所有使用者輸入的訊息皆經由 TAIDE 模型抽取語意與意圖，
再依據草稿 (Draft) 的狀態執行對應的邏輯。

root 呼叫方式：
    from agents.skin_tracking.tracking_agent import run as skin_tracking_run
    result = skin_tracking_run(user_message, user_id=..., session=state.skin_session,
                               initial_draft={"issue": "acne", "note": "..."} )
    state.skin_session = result["session"]
    if result["done"]: state.is_waiting_skin_tracking = False
"""
from __future__ import annotations

import json
import re
from datetime import date as Date, timedelta

from agents.skin_tracking.prompts import (
    CONFIRM_QUICK_REPLIES,
    CONFIRM_TEMPLATE,
    OPTIONAL_QUESTION,
    SLOT_QUESTIONS,
    SLOT_QUICK_REPLIES,
)
from agents.skin_tracking.state import SkinSession
from schemas.tracking_schema import (
    ISSUE_LABELS,
    ZONE_LABELS,
    RecordDraft,
    TrackIntent,
)
from tools.agent.tracking.skin_report_tool import build_report, render_report_text
from tools.agent.tracking.skin_extract_tool import extract_skin_draft_from_message
from tools.agent.tracking.skin_save_tool import save_skin_record

NTH_RE = re.compile(r"第\s*(\d+)\s*筆")
MIN_REPORT_DAYS = 5


class SkinTrackingAgent:

    def __init__(self, llm, store):
        """llm: 有 .chat(messages)->str 的 client（models.taide_client.TaideClient）
        store: tools.agent.tracking.skin_record_tool.SkinRecordStore"""
        self.llm = llm
        self.store = store

    # ─── 主入口：一輪對話 ───

    def handle(
        self,
        user_message: str,
        user_id: str,
        session: dict | None = None,
        initial_draft: dict | None = None,
    ) -> dict:
        ss = SkinSession.from_dict(session)
        msg = (user_message or "").strip()

        if initial_draft and not ss.draft:
            ss.draft = self._safe_draft({**initial_draft, "intent": "create"})

        # 特殊流程：列表中的「第N筆」刪除/修改（若已有歷史查詢列表）
        nth = NTH_RE.search(msg)
        if nth and ss.last_listed:
            return self._handle_nth(ss, user_id, int(nth.group(1)), msg)

        # 1) 呼叫獨立 Tool 交由 TAIDE 進行抽取與意圖判讀，並合併至草稿
        ss.draft = extract_skin_draft_from_message(self.llm, ss.draft, msg)
        draft = RecordDraft(**ss.draft)

        # 2) 意圖路由 (Intent Routing)
        if draft.intent == TrackIntent.report:
            return self._do_report(ss, user_id)

        if draft.intent == TrackIntent.query:
            return self._do_query(ss, user_id)

        if draft.intent in (TrackIntent.delete, TrackIntent.update) and not ss.last_listed:
            out = self._do_query(ss, user_id)
            out["reply"] += "\n\n要刪除或修改哪一筆呢？跟我說「第幾筆」即可。"
            return out

        # 3) create / unknown → Slot 檢查與補全
        missing = draft.missing_slots()
        if missing:
            slot = missing[0]
            ss.phase = "collect"
            return self._out(
                ss,
                SLOT_QUESTIONS[slot],
                quick_replies=SLOT_QUICK_REPLIES.get(slot, []),
            )

        if ss.phase != "confirm" and not draft.products and ss.phase != "optional":
            ss.phase = "optional"
            return self._out(
                ss,
                OPTIONAL_QUESTION,
                quick_replies=[{"label": "沒有", "value": "沒有"}],
            )

        # 4) 欄位齊全或使用者已回應 confirm/cancel，由 confirm 卡片與執行邏輯處理
        if ss.phase == "confirm":
            return self._execute_confirmed(ss, user_id)

        ss.phase = "confirm"
        return self._confirm_card(ss)

    # ─── 執行與存取 ───

    def _execute_confirmed(self, ss: SkinSession, user_id: str) -> dict:
        if ss.pending_action == "delete":
            ok = self.store.delete(user_id, ss.pending_record_id)
            return self._out(
                ss,
                "已刪除該筆紀錄。" if ok else "找不到這筆紀錄，可能已被刪除。",
                done=True,
            )

        if ss.pending_action == "update":
            ok = self.store.update(user_id, ss.pending_record_id, ss.pending_fields)
            return self._out(
                ss, "已更新紀錄！" if ok else "更新失敗，找不到這筆紀錄。", done=True
            )

        # 🚀 呼叫獨立 Save Tool，負責推算發病日、寫入 Neo4j 與檢測連勝天數
        save_result = save_skin_record(self.store, user_id, ss.draft)

        return self._out(
            ss,
            reply=save_result["message"],
            quick_replies=save_result["quick_replies"],
            done=True,
        )

    def _do_report(self, ss: SkinSession, user_id: str) -> dict:
        elig = self.store.check_eligibility(user_id, Date.today(), MIN_REPORT_DAYS)
        if not elig["eligible"]:
            return self._out(
                ss,
                f"膚況分析表需要連續 {MIN_REPORT_DAYS} 天的紀錄才能產出。\n"
                f"你目前連續 {elig['consecutive_days']} 天，再記 {elig['days_needed']} 天就可以了，加油！",
                done=True,
            )

        d_from = Date.fromisoformat(elig["streak_dates"][0])
        d_to = Date.fromisoformat(elig["streak_dates"][-1])
        recs = self.store.query(user_id, str(d_from), str(d_to))

        # 🚀 直接傳入 self.llm，由 build_report 內部自動呼叫 TAIDE 生成 summary_text
        report = build_report(
            user_id,
            recs,
            d_from,
            d_to,
            elig["consecutive_days"],
            llm_client=self.llm,
        )

        return self._out(
            ss,
            render_report_text(report),
            done=True,
            extra={"report": report.model_dump(mode="json")},
        )

    def _do_query(self, ss: SkinSession, user_id: str) -> dict:
        d_from = Date.today() - timedelta(days=14)
        recs = self.store.query(user_id, str(d_from))
        if not recs:
            return self._out(ss, "最近 14 天沒有膚況紀錄。要開始記錄今天的膚況嗎?", done=True)

        ss.last_listed = [r["record_id"] for r in recs]
        lines = ["最近 14 天的膚況紀錄："]
        for i, r in enumerate(recs, 1):
            lines.append(
                f"{i}. {r['date']}｜{ISSUE_LABELS.get(r['issue'], r['issue'])}｜"
                f"{ZONE_LABELS.get(r['zone'], r['zone'])}｜嚴重度 {r.get('severity', '—')}/5"
            )
        lines.append("\n要修改或刪除可以說「第2筆改成4分」「刪掉第3筆」。")
        return self._out(ss, "\n".join(lines))

    def _handle_nth(self, ss: SkinSession, user_id: str, n: int, msg: str) -> dict:
        if not (1 <= n <= len(ss.last_listed)):
            return self._out(ss, f"沒有第 {n} 筆喔，目前列表只有 {len(ss.last_listed)} 筆。")
        rid = ss.last_listed[n - 1]

        if "刪" in msg:
            ss.phase, ss.pending_action, ss.pending_record_id = (
                "confirm",
                "delete",
                rid,
            )
            return self._out(
                ss,
                f"確定要刪除第 {n} 筆紀錄嗎？回「確認」就刪除。",
                quick_replies=CONFIRM_QUICK_REPLIES,
            )

        # 修改：呼叫 Tool 進行 JSON 抽取
        extracted = extract_skin_draft_from_message(self.llm, {}, msg)
        fields = {
            k: v
            for k, v in extracted.items()
            if k in ("issue", "severity", "zone", "onset_date", "duration_days", "note")
            and v not in (None, "", [])
        }
        if not fields:
            return self._out(ss, "要把它改成什麼呢？例如：「第2筆改成4分」「第2筆部位改下巴」。")

        ss.phase, ss.pending_action, ss.pending_record_id = (
            "confirm",
            "update",
            rid,
        )
        ss.pending_fields = fields
        pretty = "、".join(f"{k}→{v}" for k, v in fields.items())
        return self._out(
            ss,
            f"要把第 {n} 筆改成：{pretty}，對嗎？回「確認」就更新。",
            quick_replies=CONFIRM_QUICK_REPLIES,
        )

    # ─── 輸出格式化 ───

    def _confirm_card(self, ss: SkinSession) -> dict:
        d = RecordDraft(**ss.draft)
        time_str = (
            f"從 {d.onset_date} 開始"
            if d.onset_date
            else f"持續約 {d.duration_days} 天"
            if d.duration_days is not None
            else "—"
        )
        text = CONFIRM_TEMPLATE.format(
            issue=ISSUE_LABELS.get(d.issue, "未知"),
            zone=ZONE_LABELS.get(d.zone, "未知"),
            severity=d.severity,
            time=time_str,
            products="、".join(d.products) if d.products else "無",
        )
        return self._out(ss, text, quick_replies=CONFIRM_QUICK_REPLIES)

    @staticmethod
    def _safe_draft(d: dict) -> dict:
        try:
            return RecordDraft(
                **{k: v for k, v in d.items() if k in RecordDraft.model_fields}
            ).model_dump(mode="json")
        except Exception:
            return {}

    @staticmethod
    def _out(
        ss: SkinSession,
        reply: str,
        quick_replies: list = None,
        done: bool = False,
        extra: dict = None,
    ) -> dict:
        out = {
            "reply": reply,
            "quick_replies": quick_replies or [],
            "stage": f"skin_tracking_{ss.phase}",
            "done": done,
            "session": None if done else ss.to_dict(),
        }
        if extra:
            out.update(extra)
        return out


# ─── Module-level run() ───

_agent: SkinTrackingAgent | None = None


def _get_agent() -> SkinTrackingAgent:
    global _agent
    if _agent is None:
        from models.taide_client import TaideClient
        from tools.agent.tracking.skin_record_tool import SkinRecordStore

        _agent = SkinTrackingAgent(
            TaideClient(base_url="http://localhost:8004"), SkinRecordStore()
        )
    return _agent


def run(
    user_message: str,
    user_id: str = "anonymous",
    session: dict | None = None,
    initial_draft: dict | None = None,
) -> dict:
    return _get_agent().handle(user_message, user_id, session, initial_draft)