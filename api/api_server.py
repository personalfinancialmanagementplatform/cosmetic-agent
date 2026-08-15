"""BLINK AI 後端 API — FastAPI 包裝 MAS（第一段：welcome/chat/session）"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from agents.root.orchestrator import RootAgentOrchestrator

app = FastAPI(title="BLINK AI MAS API", version="0.1")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_sessions = {}

def get_agent(user_id: str) -> RootAgentOrchestrator:
    if user_id not in _sessions:
        _sessions[user_id] = RootAgentOrchestrator(user_id=user_id)
    return _sessions[user_id]


class ChatRequest(BaseModel):
    user_id: Optional[str] = None
    session_id: Optional[str] = None   # 前端用 session_id，映射為 user_id
    message: str
    flow: Optional[str] = None

    @property
    def uid(self) -> str:
        return self.user_id or self.session_id or "anonymous"


def _stage_to_route(stage: str) -> str:
    """把後端 stage 映射成前端的 RootRoute"""
    if stage.startswith("skin_tracking"):
        return "skin_record"
    if stage.startswith(("clarification", "pain_gain")):
        return "clarify"
    if stage.startswith("guarded"):
        return "clarify"
    return "product_search"


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "sessions": len(_sessions)}


@app.get("/api/v1/welcome")
def welcome(user_id: str = "anonymous"):
    return get_agent(user_id).get_welcome()


@app.post("/api/v1/chat")
def chat(req: ChatRequest):
    agent = get_agent(req.uid)
    if req.flow == "skin_record" and agent.state.active_agent != "skin_tracking" \
            and not agent.state.history:
        agent.process("cycle_skin_tracking")
    return agent.process(req.message)


@app.post("/api/chat/message")
def chat_message(req: ChatRequest):
    """前端統一入口（她的 sendRootMessage 打這裡）：
    交給 Root Agent 全流程處理，回傳附加 route/sessionId 相容前端型別"""
    agent = get_agent(req.uid)
    result = agent.process(req.message)
    # 前端泡泡是純文字，清掉 markdown 粗體符號
    if isinstance(result.get("reply"), str):
        result["reply"] = result["reply"].replace("**", "")
    result["route"] = _stage_to_route(result.get("stage", ""))
    result["sessionId"] = req.uid
    return result


@app.post("/api/v1/session/clear")
def clear_session(user_id: str = "anonymous"):
    if user_id in _sessions:
        _sessions[user_id].state.reset()
    return {"ok": True, "message": "已建立新對話"}
"""
BLINK AI API 第三段：skin-records CRUD + reports
用法：把本檔內容 append 到 api/api_server.py 尾端（或 import 進去），重啟 uvicorn。
對接：tools/agent/tracking/skin_record_tool.SkinRecordStore（Neo4j）
     tools/agent/tracking/skin_report_tool.build_report / render_report_text
"""
# ══════════ 第三段：skin-records CRUD + reports ══════════
from datetime import date as _Date
from fastapi import HTTPException

from tools.agent.tracking.skin_record_tool import SkinRecordStore
from tools.agent.tracking.skin_save_tool import save_skin_record
from tools.agent.tracking.skin_report_tool import build_report, render_report_text

_store = None

def get_store() -> SkinRecordStore:
    global _store
    if _store is None:
        _store = SkinRecordStore()   # 讀 .env 的 NEO4J_URI/USER/PASSWORD
    return _store


class SkinRecordCreate(BaseModel):
    user_id: str = "anonymous"
    issue: str                      # dryness / acne / redness ...
    zone: str                       # left_cheek / chin / forehead ...
    severity: int                   # 1~5
    note: str = ""
    products: list[str] = []
    duration_days: Optional[int] = None


class SkinRecordPatch(BaseModel):
    user_id: str = "anonymous"
    severity: Optional[int] = None
    note: Optional[str] = None
    issue: Optional[str] = None
    zone: Optional[str] = None


@app.post("/api/skin-records")
def create_skin_record(req: SkinRecordCreate):
    """膚況紀錄表單直存（結構化路徑，不經 TAIDE）
    走 save_skin_record 以套用同學的標準化＋連勝天數計算"""
    if not (1 <= req.severity <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    draft = {
        "intent": "create",
        "issue": req.issue,
        "zone": req.zone,
        "severity": req.severity,
        "note": req.note,
        "products": req.products,
        "duration_days": req.duration_days,
    }
    try:
        result = save_skin_record(get_store(), req.user_id, draft)
        return {"ok": True, **(result or {})}
    except Exception as e:
        raise HTTPException(500, f"存檔失敗：{e}")


@app.get("/api/skin-records")
def list_skin_records(user_id: str = "anonymous",
                      date_from: Optional[str] = None,
                      date_to: Optional[str] = None):
    """歷史紀錄查詢（date_from/date_to 格式 YYYY-MM-DD，可省略）"""
    try:
        records = get_store().query(user_id, date_from=date_from, date_to=date_to)
        return {"ok": True, "count": len(records), "records": records}
    except TypeError:
        # 同學的 query 若沒有 date_to 參數
        records = get_store().query(user_id, date_from=date_from)
        return {"ok": True, "count": len(records), "records": records}
    except Exception as e:
        raise HTTPException(500, f"查詢失敗：{e}")


@app.patch("/api/skin-records/{record_id}")
def patch_skin_record(record_id: str, req: SkinRecordPatch):
    """修改紀錄（只更新有帶的欄位）"""
    fields = {k: v for k, v in req.model_dump().items()
              if k != "user_id" and v is not None}
    if not fields:
        raise HTTPException(400, "沒有要更新的欄位")
    if "severity" in fields and not (1 <= fields["severity"] <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    ok = get_store().update(req.user_id, record_id, fields)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄")
    return {"ok": True, "updated": list(fields.keys())}


@app.delete("/api/skin-records/{record_id}")
def delete_skin_record(record_id: str, user_id: str = "anonymous"):
    ok = get_store().delete(user_id, record_id)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄，可能已被刪除")
    return {"ok": True}


@app.get("/api/skin-reports/current")
def current_skin_report(user_id: str = "anonymous"):
    """最新膚況分析：先查連續天數資格，不足回進度非error（前端畫進度條）"""
    store = get_store()
    try:
        elig = store.check_eligibility(user_id, min_days=5)
    except Exception as e:
        raise HTTPException(500, f"資格查詢失敗：{e}")

    if not elig.get("eligible", False):
        return {
            "ok": True, "eligible": False,
            "streak_days": elig.get("consecutive_days", elig.get("streak_days", 0)),
            "min_days": 5,
            "message": "膚況分析表需要連續 5 天的紀錄才能產出，繼續加油！",
        }

    try:
        report = build_report(store, user_id)          # 簽名若不同見下方 fallback
    except TypeError:
        records = store.query(user_id)
        report = build_report(records)
    try:
        text = render_report_text(report)
    except Exception:
        text = str(report)

    return {"ok": True, "eligible": True,
            "report_text": text,
            "report": report.model_dump() if hasattr(report, "model_dump") else report}


# ══════════ 第三段：skin-records CRUD + reports ══════════
from fastapi import HTTPException

from tools.agent.tracking.skin_record_tool import SkinRecordStore
from tools.agent.tracking.skin_save_tool import save_skin_record
from tools.agent.tracking.skin_report_tool import build_report, render_report_text

_store = None

def get_store() -> SkinRecordStore:
    global _store
    if _store is None:
        _store = SkinRecordStore()
    return _store


class SkinRecordCreate(BaseModel):
    user_id: str = "anonymous"
    issue: str
    zone: str
    severity: int
    note: str = ""
    products: list[str] = []
    duration_days: Optional[int] = None


class SkinRecordPatch(BaseModel):
    user_id: str = "anonymous"
    severity: Optional[int] = None
    note: Optional[str] = None
    issue: Optional[str] = None
    zone: Optional[str] = None


@app.post("/api/skin-records")
def create_skin_record(req: SkinRecordCreate):
    if not (1 <= req.severity <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    draft = {
        "intent": "create", "issue": req.issue, "zone": req.zone,
        "severity": req.severity, "note": req.note,
        "products": req.products, "duration_days": req.duration_days,
    }
    try:
        result = save_skin_record(get_store(), req.user_id, draft)
        return {"ok": True, **(result or {})}
    except Exception as e:
        raise HTTPException(500, f"存檔失敗：{e}")


@app.get("/api/skin-records")
def list_skin_records(user_id: str = "anonymous",
                      date_from: Optional[str] = None,
                      date_to: Optional[str] = None):
    try:
        records = get_store().query(user_id, date_from=date_from, date_to=date_to)
    except TypeError:
        records = get_store().query(user_id, date_from=date_from)
    except Exception as e:
        raise HTTPException(500, f"查詢失敗：{e}")
    return {"ok": True, "count": len(records), "records": records}


@app.patch("/api/skin-records/{record_id}")
def patch_skin_record(record_id: str, req: SkinRecordPatch):
    fields = {k: v for k, v in req.model_dump().items()
              if k != "user_id" and v is not None}
    if not fields:
        raise HTTPException(400, "沒有要更新的欄位")
    if "severity" in fields and not (1 <= fields["severity"] <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    ok = get_store().update(req.user_id, record_id, fields)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄")
    return {"ok": True, "updated": list(fields.keys())}


@app.delete("/api/skin-records/{record_id}")
def delete_skin_record(record_id: str, user_id: str = "anonymous"):
    ok = get_store().delete(user_id, record_id)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄，可能已被刪除")
    return {"ok": True}


@app.get("/api/skin-reports/current")
def current_skin_report(user_id: str = "anonymous"):
    store = get_store()
    try:
        elig = store.check_eligibility(user_id, min_days=5)
    except Exception as e:
        raise HTTPException(500, f"資格查詢失敗：{e}")

    if not elig.get("eligible", False):
        return {"ok": True, "eligible": False,
                "streak_days": elig.get("consecutive_days", elig.get("streak_days", 0)),
                "min_days": 5,
                "message": "膚況分析表需要連續 5 天的紀錄才能產出，繼續加油！"}

    try:
        report = build_report(store, user_id)
    except TypeError:
        report = build_report(store.query(user_id))
    try:
        text = render_report_text(report)
    except Exception:
        text = str(report)
    return {"ok": True, "eligible": True, "report_text": text,
            "report": report.model_dump() if hasattr(report, "model_dump") else report}


# ══════════ 前端相容層：skin-records 她的payload / profile / checkin ══════════
from datetime import datetime, timezone

_REGION_TO_ZONE = {"t_zone": "t_zone", "left_cheek": "left_cheek",
                   "right_cheek": "right_cheek", "chin": "chin"}
_CONDITION_TO_ISSUE = {
    "dryness": "dryness", "oiliness": "oiliness", "tightness": "dryness",
    "redness_feeling": "redness", "roughness": "dryness",
    "sticky_feeling": "oiliness", "stable": "stable",
}

class FrontendSkinRecord(BaseModel):
    recordDate: Optional[str] = None
    region: str
    conditions: list[str]
    severity: int
    notes: str = ""
    user_id: Optional[str] = None
    session_id: Optional[str] = None


@app.post("/api/skin-records/frontend")
def create_skin_record_frontend(req: FrontendSkinRecord):
    """前端 SkinRecordPayload 直入口（欄位映射後走同一 save）"""
    uid = req.user_id or req.session_id or "anonymous"
    issue = _CONDITION_TO_ISSUE.get(req.conditions[0], req.conditions[0]) \
            if req.conditions else "stable"
    extra = "、".join(req.conditions[1:]) if len(req.conditions) > 1 else ""
    note = req.notes + (f"（另有：{extra}）" if extra else "")
    draft = {"intent": "create", "issue": issue,
             "zone": _REGION_TO_ZONE.get(req.region, req.region),
             "severity": req.severity, "note": note, "products": []}
    try:
        result = save_skin_record(get_store(), uid, draft)
        return {"ok": True, **(result or {})}
    except Exception as e:
        raise HTTPException(500, f"存檔失敗：{e}")


class ProfileForm(BaseModel):
    name: str = ""
    gender: str = ""
    birthday: str = ""
    email: str = ""
    lineBound: bool = False
    skinType: str = ""
    allergens: list[str] = []
    otherAllergen: str = ""
    customerType: str = ""
    user_id: Optional[str] = None
    session_id: Optional[str] = None

_SKINTYPE_MAP = {"油性肌": "oily", "乾性肌": "dry", "中性肌": "normal",
                 "混合肌": "combination", "敏感肌": "sensitive"}


@app.put("/api/user/profile")
def save_profile(req: ProfileForm):
    """存個人檔案 + 同步 Global Memory（膚質/過敏原→推薦過濾）"""
    uid = req.user_id or req.session_id or "anonymous"
    from database.cosmetic_db_router import db_router as db
    doc = req.model_dump()
    doc["user_id"] = uid
    doc["updated_at"] = datetime.now(timezone.utc).isoformat()
    db["user_profiles"].update_one({"user_id": uid}, {"$set": doc}, upsert=True)

    # 同步 Global Memory：膚質 + 過敏原→disliked_ingredients
    try:
        agent = get_agent(uid)
        if req.skinType:
            agent.memory.set('skin_type', _SKINTYPE_MAP.get(req.skinType, req.skinType))
        allergens = list(req.allergens)
        if req.otherAllergen:
            allergens.append(req.otherAllergen)
        if allergens:
            agent.memory.set('disliked_ingredients', allergens)
        agent.memory.save()
    except Exception as e:
        print(f"[profile] memory 同步失敗（不影響存檔）：{e}")
    return {"ok": True}


@app.get("/api/v1/profile")
def get_profile(user_id: str = "anonymous"):
    from database.cosmetic_db_router import db_router as db
    doc = db["user_profiles"].find_one({"user_id": user_id}, {"_id": 0})
    return {"ok": True, "profile": doc or {}}


@app.post("/api/checkin")
def daily_checkin(user_id: str = "anonymous", session_id: Optional[str] = None):
    """每日簽到：日重複不重計，回累積點數"""
    uid = user_id if user_id != "anonymous" else (session_id or "anonymous")
    from database.cosmetic_db_router import db_router as db
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    col = db["daily_checkins"]
    if col.find_one({"user_id": uid, "date": today}):
        total = col.count_documents({"user_id": uid}) * 10
        return {"points": total, "already": True}
    col.insert_one({"user_id": uid, "date": today,
                    "created_at": datetime.now(timezone.utc).isoformat()})
    total = col.count_documents({"user_id": uid}) * 10
    return {"points": total, "already": False}
