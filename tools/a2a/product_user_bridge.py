# tools/a2a/product_user_bridge.py
"""
商品分析/Root Agent → 使用者分析 Agent 的 A2A 回寫橋（adapter）

對接tools/user/behavior_event_tool.record_behavior_event(user_id, event)：
  - 事件翻譯schema（event_type 白名單 + feedback_type 等欄位）
  - 白名單沒有的事件（如推薦曝光）→ fallback 寫 memory_db.behavior_events
  - 任何失敗吞掉，絕不影響推薦主流程
"""
import sys
import os
from datetime import datetime, timezone

base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

# ── 接同學的正式入口 ──
_record = None
try:
    from tools.user.behavior_event_tool import record_behavior_event as _record
    print("🔗 [ProductUserBridge] 已接上 behavior_event_tool.record_behavior_event")
except Exception as _e:
    print(f"ℹ️ [ProductUserBridge] 未接 behavior_event_tool（{_e}），全部走 memory_db fallback")

# ── memory_db fallback ──
_events_col = None

def _get_events_col():
    global _events_col
    if _events_col is None:
        from pymongo import MongoClient
        uri = os.getenv(
            "MEMORY_DB_URI",
            "mongodb+srv://emilyhuang2727_db_user:tMBxWs3sLp8UfUPy@cluster0.csgpxpp.mongodb.net/",
        )
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        _events_col = client["memory_db"]["behavior_events"]
    return _events_col


def _fallback_write(user_id: str, event_type: str, payload: dict) -> dict:
    try:
        _get_events_col().insert_one({
            "user_id":    user_id or "anonymous",
            "event_type": event_type,
            "payload":    payload or {},
            "source":     "product_agent",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        return {"ok": True, "via": "memory_db"}
    except Exception as e:
        print(f"❌ [ProductUserBridge] fallback 寫入失敗（吞掉）：{e}")
        return {"ok": False, "via": "dropped", "reason": str(e)}


def _peer_write(user_id: str, event: dict) -> dict:
    """走同學的正式管道，失敗降級 fallback"""
    if _record is None:
        return _fallback_write(user_id, event.get("event_type", "unknown"), event)
    try:
        r = _record(user_id=user_id or "anonymous", event=event)
        return {"ok": True, "via": "peer_tool", "event_id": r.get("event_id")}
    except Exception as e:
        print(f"⚠️ [ProductUserBridge] peer_tool 失敗，降級 memory_db：{e}")
        return _fallback_write(user_id, event.get("event_type", "unknown"), event)


# ──────────────────────────────────────────
# 三個語意化入口（orchestrator 呼叫這些）
# ──────────────────────────────────────────

def emit_recommend_shown(user_id: str, intent, products: list) -> dict:
    """
    推薦曝光。同學的 VALID_EVENT_TYPES 目前沒有「曝光」類型，
    先走 memory_db fallback；她加了 'recommendation_shown' 之後改走 peer。
    """
    payload = {
        "skin_type":        getattr(getattr(intent, 'skin_type', None), 'value', 'unknown'),
        "concern":          list(getattr(intent, 'concern', []) or []),
        "product_category": getattr(getattr(intent, 'product_category', None), 'value', '不明'),
        "products": [
            {
                "id":         p.get('id'),
                "name":       p.get('name', '')[:40],
                "rank":       i + 1,
                "price":      p.get('price', 0),
                "is_partner": bool(p.get('is_partner')),
                "score":      p.get('score', 0),
            }
            for i, p in enumerate(products[:5])
        ],
    }
    event = {
        "event_type":    "recommendation_shown",
        "event_source":  "agent_trace",
        "signal_type":   "system",
        "agent_name":    "product_agent",
        "category":      payload.get("product_category"),
        "product_names": [pp["name"] for pp in payload.get("products", [])],
        "product_ids":   [pp["id"] for pp in payload.get("products", []) if pp.get("id")],
        "skin_concerns": payload.get("concern", []),
        "metadata":      payload,
    }
    return _peer_write(user_id, event)


def emit_rank_feedback(user_id: str, feedback_text: str, products: list, intent=None) -> dict:
    """排序回饋 → 同學 schema：recommendation_feedback + refine"""
    event = {
        "event_type":    "recommendation_feedback",
        "event_source":  "conversation",
        "signal_type":   "explicit",
        "feedback_type": "refine",
        "agent_name":    "product_agent",
        "source_text":   (feedback_text or "")[:300],
        "product_names": [p.get('name', '')[:40] for p in (products or [])[:5]],
        "product_ids":   [p.get('id') for p in (products or [])[:5] if p.get('id')],
        "category":      getattr(getattr(intent, 'product_category', None), 'value', None) if intent else None,
        "metadata":      {"bridge": "product_user_bridge", "kind": "rank_feedback"},
    }
    return _peer_write(user_id, event)


# Cycle 行為 → 同學 schema 的映射表
_CYCLE_EVENT_MAP = {
    "cycle_more":             ("alternative_requested",   None),
    "cycle_change_category":  ("recommendation_refined",  "refine"),
    "cycle_change_condition": ("recommendation_refined",  "refine"),
    "cycle_rank_feedback":    ("recommendation_feedback", "refine"),
    "cycle_skin_tracking":    ("skin_concern_expressed",  None),
}

def emit_cycle_action(user_id: str, action: str, intent=None) -> dict:
    """Cycle Loop 行為 → 映射到同學的 event_type；映射不到走 fallback"""
    mapped = _CYCLE_EVENT_MAP.get(action)
    if not mapped:
        return _fallback_write(user_id, "cycle_action", {"action": action})

    event_type, feedback_type = mapped
    event = {
        "event_type":   event_type,
        "event_source": "ui",
        "signal_type":  "explicit",
        "agent_name":   "root_agent",
        "category":     getattr(getattr(intent, 'product_category', None), 'value', None) if intent else None,
        "metadata":     {"bridge": "product_user_bridge", "cycle_action": action},
    }
    if feedback_type:
        event["feedback_type"] = feedback_type
    return _peer_write(user_id, event)


if __name__ == '__main__':
    print("=== ProductUserBridge（adapter 版）測試 ===")
    print(f"peer 接通：{_record is not None}")
    r1 = emit_rank_feedback("test_bridge_001", "價格太高想要便宜的", [{"name": "測試商品", "id": "x1"}])
    print(f"rank_feedback → {r1}")
    r2 = emit_cycle_action("test_bridge_001", "cycle_change_category")
    print(f"cycle_action → {r2}")
    r3 = emit_recommend_shown("test_bridge_001", None, [{"name": "測試商品", "id": "x1", "price": 299}])
    print(f"recommend_shown → {r3}")
