"""Skin Tracking conversation state machine.

Semantic extraction and persistence are injected boundaries. This module owns only
dialogue state, intent routing and explicit confirmation before writes.

root 呼叫方式：
    from agents.skin_tracking.tracking_agent import run as skin_tracking_run
    result = skin_tracking_run(user_message, user_id=..., session=state.skin_session,
                               initial_draft={"issue": "acne", "note": "..."} )
    state.skin_session = result["session"]
    if result["done"]: state.is_waiting_skin_tracking = False
"""
from __future__ import annotations

import re
from datetime import date as Date, timedelta
from typing import Protocol

from agents.skin_tracking.extraction import SkinExtractionProvider
from agents.skin_tracking.prompts import (
    CONFIRM_QUICK_REPLIES,
    CONFIRM_TEMPLATE,
    OPTIONAL_QUESTION,
    SLOT_CARD_TITLES,
    SLOT_QUESTIONS,
    SLOT_QUICK_REPLIES,
    STABILITY_CONFIRM_QUESTION,
    STABILITY_CONFIRM_QUICK_REPLIES,
)
from agents.skin_tracking.state import SkinSession
from schemas.tracking_schema import (
    ISSUE_LABELS,
    RECORD_STATUS_LABELS,
    ZONE_LABELS,
    RecordDraft,
    RecordStatus,
    StabilitySource,
    TrackIntent,
)
from tools.agent.tracking.skin_report_tool import build_report, render_report_text
from tools.agent.tracking.skin_extract_tool import (
    extract_skin_drafts_from_message,
    extract_skin_drafts_with_metadata,
)
from tools.agent.tracking.skin_save_tool import save_skin_record

NTH_RE = re.compile(r"第\s*(\d+)\s*筆")
MIN_REPORT_DAYS = 5
CONFIRM_WORDS = {"確認", "確定", "是", "對", "好", "ok", "yes", "confirm_yes"}
CANCEL_WORDS = {"取消", "算了", "不要", "停止", "離開", "cancel"}
STABILITY_CONFIRM_WORDS = CONFIRM_WORDS | {"confirm_stable", "是，維持穩定", "維持穩定"}
STABILITY_DECLINE_WORDS = {
    "record_only",
    "先只記錄",
    "不是",
    "否",
    "不穩定",
    "不確定",
    "不知道",
    "不要",
}


class ChatModel(Protocol):
    """Optional text model used by report generation, not semantic extraction."""

    def chat(self, messages: list[dict], **kwargs) -> str: ...


class SkinRecordRepository(Protocol):
    def create(self, user_id: str, rec: dict) -> str: ...
    def query(self, user_id: str, date_from=None, date_to=None, issue=None, zone=None) -> list[dict]: ...
    def update(self, user_id: str, record_id: str, fields: dict) -> bool: ...
    def delete(self, user_id: str, record_id: str) -> bool: ...
    def check_eligibility(self, user_id: str, today=None, min_days: int = 5) -> dict: ...


class SkinTrackingAgent:

    def __init__(
        self,
        extractor: SkinExtractionProvider,
        store: SkinRecordRepository,
        report_model: ChatModel | None = None,
    ):
        """Dependencies are injected so the state machine stays deployment-neutral."""
        self.extractor = extractor
        self.store = store
        self.report_model = report_model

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
        was_confirming_create = ss.phase == "confirm" and ss.pending_action is None
        skip_stability_prompt = False

        # Stability confirmation is independent from the final write confirmation.
        if ss.phase == "stability_confirm":
            if msg.lower() in STABILITY_CONFIRM_WORDS:
                self._mark_stability_confirmed(ss)
                self._clear_stability_confirmation(ss)
                return self._continue_create_flow(ss)
            if msg.lower() in STABILITY_DECLINE_WORDS:
                self._clear_stability_confirmation(ss)
                return self._continue_create_flow(ss)

            # Any other reply is not consent. Keep recorded and process its content once.
            self._clear_stability_confirmation(ss)
            skip_stability_prompt = True

        if msg.lower() in CANCEL_WORDS:
            return self._out(ss, "已取消這次膚況操作。", done=True)

        # 確認是有副作用操作的唯一入口；其他文字視為修正內容，重新抽取。
        if ss.phase == "confirm" and msg.lower() in CONFIRM_WORDS:
            return self._execute_confirmed(ss, user_id)

        # 🔧 collect 快徑：純數字回答（「1」「3分」）直填第一個缺 severity 的草稿，
        # 免走 extract（GPT 對孤立數字抽不出 severity 會原地重問）。
        # fullmatch 嚴格限定純數字——「3天前開始」這類含數字的 onset 回答不會誤觸。
        if ss.phase == "collect":
            _drafts = ss.drafts or ([ss.draft] if ss.draft else [])
            # 找「當前追問中」的草稿：第一個 sev 缺 或 (sev有但時間缺) 的
            _cur = next((d for d in _drafts
                         if d.get("severity") is None
                         or (d.get("onset_date") is None and d.get("duration_days") is None)), None)
            if _cur is not None:
                _CN = {"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}

                # 固定部位按鈕不需要依賴 LLM 猜測；複選時將同一問題拆成多筆草稿。
                _selected_zones = [
                    zone
                    for zone, label in ZONE_LABELS.items()
                    if label in msg
                ]
                if _cur.get("zone") is None and _selected_zones:
                    _current_index = _drafts.index(_cur)
                    _expanded = [
                        {**_cur, "zone": zone.value}
                        for zone in _selected_zones
                    ]
                    _drafts[_current_index:_current_index + 1] = _expanded
                    ss.drafts = _drafts
                    ss.draft = _drafts[0]
                    return self._continue_create_flow(ss)

                if _cur.get("severity") is None and re.fullmatch(r"[1-5]\s*分?", msg):
                    # 正在問 severity：純數字直填「這一筆」（不跨筆誤吃）
                    _cur["severity"] = int(msg[0])
                    ss.draft = _drafts[0]
                    return self._continue_create_flow(ss)
                if _cur.get("severity") is not None:
                    # 固定時間按鈕直接填值，避免模型漏抽取後重複同一題。
                    _quick_time_days = {
                        "今天開始": 0,
                        "3天前開始": 3,
                        "一週前開始": 7,
                        "一個月以上": 30,
                    }
                    if msg in _quick_time_days:
                        _cur["duration_days"] = _quick_time_days[msg]
                        ss.drafts = _drafts
                        ss.draft = _drafts[0]
                        return self._continue_create_flow(ss)

                    # 正在問 onset：純數字/中文數字（含「天」可有可無）→ duration_days
                    _m = re.fullmatch(r"([一二三四五六七八九十\d]+)\s*天?", msg)
                    if _m:
                        _tok = _m.group(1)
                        _days = int(_tok) if _tok.isdigit() else _CN.get(_tok)
                        if _days:
                            _cur["duration_days"] = _days
                            ss.draft = _drafts[0]
                            return self._continue_create_flow(ss)

        if initial_draft and not ss.draft:
            ss.draft = self._safe_draft({**initial_draft, "intent": "create"})
            ss.drafts = [ss.draft]

        # 特殊流程：列表中的「第N筆」刪除/修改（若已有歷史查詢列表）
        nth = NTH_RE.search(msg)
        if nth and ss.last_listed:
            return self._handle_nth(ss, user_id, int(nth.group(1)), msg)

        # The extractor reads only this message; the merge tool preserves prior slots.
        current_drafts = getattr(ss, "drafts", None) or ([ss.draft] if ss.draft else [])
        extraction = extract_skin_drafts_with_metadata(self.extractor, current_drafts, msg)
        extracted_drafts = extraction.drafts

        # 同時寫回 ss.draft (第一筆) 與 ss.drafts (完整列表)，維護雙向相容性
        ss.drafts = extracted_drafts
        ss.draft = extracted_drafts[0] if extracted_drafts else {}

        # 確認卡上的自然語言修正仍屬於原本的新增操作，不應被「改成」誤判成歷史更新。
        if was_confirming_create:
            for draft in ss.drafts:
                draft["intent"] = TrackIntent.create.value
            ss.draft = ss.drafts[0]

        first_draft_obj = RecordDraft(**ss.draft)

        # 2) 意圖路由 (Intent Routing)
        if first_draft_obj.intent == TrackIntent.report:
            return self._do_report(ss, user_id)

        if first_draft_obj.intent == TrackIntent.query:
            return self._do_query(ss, user_id)

        if first_draft_obj.intent in (TrackIntent.delete, TrackIntent.update) and not ss.last_listed:
            out = self._do_query(ss, user_id)
            out["reply"] += "\n\n要刪除或修改哪一筆呢？跟我說「第幾筆」即可。"
            return out

        if extraction.ambiguous_stability_indexes and not skip_stability_prompt:
            ss.pending_stability_draft_indexes = extraction.ambiguous_stability_indexes
            ss.phase = "stability_confirm"
            return self._out(
                ss,
                STABILITY_CONFIRM_QUESTION,
                quick_replies=STABILITY_CONFIRM_QUICK_REPLIES,
                cards=[
                    self._choice_card(
                        "確認膚況狀態",
                        STABILITY_CONFIRM_QUICK_REPLIES,
                    )
                ],
            )

        return self._continue_create_flow(ss)

    def _continue_create_flow(self, ss: SkinSession) -> dict:
        """Advance slot filling after extraction or stability resolution."""
        first_draft_obj = RecordDraft(**ss.draft)

        target_draft = None
        target_idx = 0

        for idx, d_dict in enumerate(ss.drafts):
            d_obj = RecordDraft(**d_dict)
            if d_obj.missing_slots():
                target_draft = d_obj
                target_idx = idx
                break

        if target_draft:
            missing = target_draft.missing_slots()
            slot = missing[0]
            ss.phase = "collect"
            
            # 若草稿多於 1 筆，在提示前加上「第 N 筆【部位】」標示，讓使用者清楚明白追問對象
            zone_name = ZONE_LABELS.get(target_draft.zone, "") if target_draft.zone else ""
            if len(ss.drafts) > 1:
                prefix = f"關於第 {target_idx + 1} 筆【{zone_name}】的紀錄，" if zone_name else f"關於第 {target_idx + 1} 筆紀錄，"
            else:
                prefix = f"關於【{zone_name}】的紀錄，" if zone_name else ""

            options = SLOT_QUICK_REPLIES.get(slot, [])
            return self._out(
                ss,
                f"{prefix}{SLOT_QUESTIONS[slot]}",
                quick_replies=options,
                cards=[
                    self._choice_card(
                        SLOT_CARD_TITLES.get(slot, "請選擇"),
                        options,
                    )
                ] if options else [],
            )

        # 保養品可選追問檢查
        if ss.phase != "confirm" and not first_draft_obj.products and ss.phase != "optional":
            ss.phase = "optional"
            options = [{"label": "沒有", "value": "沒有"}]
            return self._out(
                ss,
                OPTIONAL_QUESTION,
                quick_replies=options,
                cards=[self._choice_card("目前使用產品", options)],
            )

        # 4) 所有草稿欄位皆齊全或已回應 confirm，進行確認卡片或批次寫入
        ss.phase = "confirm"
        return self._confirm_card(ss)

    @staticmethod
    def _mark_stability_confirmed(ss: SkinSession) -> None:
        """Apply agent-confirmed stability only to drafts named by the pending prompt."""
        for index in ss.pending_stability_draft_indexes:
            if not 0 <= index < len(ss.drafts):
                continue
            draft = {
                **ss.drafts[index],
                "record_status": RecordStatus.stable.value,
                "stability_source": StabilitySource.agent_confirmed.value,
            }
            ss.drafts[index] = RecordDraft(**draft).model_dump(mode="json")
        ss.draft = ss.drafts[0] if ss.drafts else {}

    @staticmethod
    def _clear_stability_confirmation(ss: SkinSession) -> None:
        ss.pending_stability_draft_indexes = []
        ss.phase = "collect"

    # ─── 執行與存取 ───

    def _execute_confirmed(self, ss: SkinSession, user_id: str) -> dict:
        if ss.pending_action == "delete":
            ok = self.store.delete(user_id, ss.pending_record_id)
            return self._out(
                ss,
                "已刪除該筆紀錄。" if ok else "找不到這筆紀錄，可能已被刪除。",
                done=True,
                extra={"operation": {"type": "delete", "ok": ok, "record_id": ss.pending_record_id}},
            )

        if ss.pending_action == "update":
            ok = self.store.update(user_id, ss.pending_record_id, ss.pending_fields)
            return self._out(
                ss,
                "已更新紀錄！" if ok else "更新失敗，找不到這筆紀錄。",
                done=True,
                extra={"operation": {"type": "update", "ok": ok, "record_id": ss.pending_record_id}},
            )

        # 🚀 呼叫獨立 Save Tool，批次存入 ss.drafts 中的所有草稿紀錄
        save_messages = []
        all_quick_replies = []
        saved_records = []
        latest_eligibility = None

        drafts_to_save = getattr(ss, "drafts", None) or [ss.draft]
        for d in drafts_to_save:
            save_result = save_skin_record(self.store, user_id, d)
            save_messages.append(save_result["message"])
            saved_records.append({"record_id": save_result["record_id"], **d})
            latest_eligibility = save_result["eligibility"]
            if save_result.get("quick_replies"):
                all_quick_replies.extend(save_result["quick_replies"])

        return self._out(
            ss,
            reply="\n\n".join(save_messages),
            quick_replies=all_quick_replies,
            done=True,
            extra={"records": saved_records, "eligibility": latest_eligibility},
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

        # Report copy is a separate optional dependency from semantic extraction.
        report = build_report(
            user_id,
            recs,
            d_from,
            d_to,
            elig["consecutive_days"],
            llm_client=self.report_model,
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
        return self._out(ss, "\n".join(lines), extra={"records": recs})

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
                cards=[self._choice_card("確認刪除紀錄", CONFIRM_QUICK_REPLIES)],
            )

        # Updates use the same structured extractor but only allow mutable record fields.
        extracted_list = extract_skin_drafts_from_message(self.extractor, [], msg)
        extracted = extracted_list[0] if extracted_list else {}

        fields = {
            k: v
            for k, v in extracted.items()
            if k in (
                "issue",
                "severity",
                "zone",
                "onset_date",
                "duration_days",
                "note",
                "record_status",
                "stability_source",
            )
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
            cards=[self._choice_card("確認更新紀錄", CONFIRM_QUICK_REPLIES)],
        )

    # ─── 輸出格式化 ───

    def _confirm_card(self, ss: SkinSession) -> dict:
        drafts = getattr(ss, "drafts", None) or [ss.draft]
        text_cards = []
        summary_cards = []

        for idx, d_dict in enumerate(drafts, 1):
            d = RecordDraft(**d_dict)
            issue_label = ISSUE_LABELS.get(d.issue, "未知")
            zone_label = ZONE_LABELS.get(d.zone, "未知")
            time_str = (
                f"從 {d.onset_date} 開始"
                if d.onset_date
                else f"持續約 {d.duration_days} 天"
                if d.duration_days is not None
                else "—"
            )
            products_label = "、".join(d.products) if d.products else "無"
            status_label = RECORD_STATUS_LABELS[d.record_status]
            card_text = CONFIRM_TEMPLATE.format(
                issue=issue_label,
                zone=zone_label,
                severity=d.severity,
                time=time_str,
                products=products_label,
                record_status=status_label,
            )
            if len(drafts) > 1:
                text_cards.append(f"【紀錄 {idx}】\n{card_text}")
            else:
                text_cards.append(card_text)

            summary_cards.append(
                {
                    "type": "summary",
                    "title": f"膚況紀錄 {idx}" if len(drafts) > 1 else "膚況紀錄確認",
                    "fields": [
                        {"label": "問題", "value": issue_label},
                        {"label": "部位", "value": zone_label},
                        {"label": "嚴重度", "value": f"{d.severity}/5"},
                        {"label": "時間", "value": time_str},
                        {"label": "使用產品", "value": products_label},
                        {"label": "紀錄狀態", "value": status_label},
                    ],
                    "actions": CONFIRM_QUICK_REPLIES,
                }
            )

        final_text = "\n\n".join(text_cards)
        return self._out(
            ss,
            final_text,
            quick_replies=CONFIRM_QUICK_REPLIES,
            cards=summary_cards,
        )

    @staticmethod
    def _choice_card(title: str, options: list[dict]) -> dict:
        return {
            "type": "choice",
            "title": title,
            "options": options,
        }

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
        cards: list = None,
        done: bool = False,
        extra: dict = None,
    ) -> dict:
        out = {
            "reply": reply,
            "quick_replies": quick_replies or [],
            "cards": cards or [],
            "stage": f"skin_tracking_{ss.phase}",
            "done": done,
            "session": None if done else ss.to_dict(),
        }
        if extra:
            out.update(extra)
        return out


# ─── 舊 Root 呼叫點的薄相容層（必須由組裝層先 configure） ───

_agent: SkinTrackingAgent | None = None


def configure(
    extractor: SkinExtractionProvider,
    store: SkinRecordRepository,
    report_model: ChatModel | None = None,
) -> SkinTrackingAgent:
    """Configure the compatibility entrypoint from the application composition layer."""
    global _agent
    _agent = SkinTrackingAgent(extractor, store, report_model)
    return _agent


def reset_configuration() -> None:
    global _agent
    _agent = None


def run(
    user_message: str,
    user_id: str = "anonymous",
    session: dict | None = None,
    initial_draft: dict | None = None,
) -> dict:
    if _agent is None:
        raise RuntimeError(
            "Skin Tracking 尚未設定。請由組裝層先呼叫 "
            "agents.skin_tracking.tracking_agent.configure(extractor, store)。"
        )
    return _agent.handle(user_message, user_id, session, initial_draft)
