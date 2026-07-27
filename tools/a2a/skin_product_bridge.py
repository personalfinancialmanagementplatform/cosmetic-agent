# tools/a2a/skin_product_bridge.py
"""
膚況追蹤 Agent → 商品分析 Agent 的 A2A 橋
呼叫同學的 export_skin_context_tool 取得 Skin Context，
轉成商品排序可用的 {skin_tags, risk_flags, concern_hints}。
任何失敗回 None，絕不影響推薦主流程。
"""
import sys, os
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)

# condition → 中文訴求 對應（併入 concern 匹配用）
_CONDITION_TO_CONCERN = {
    "dryness": "保濕", "acne": "抗痘", "redness": "舒敏",
    "oiliness": "控油", "sensitivity": "舒敏", "wrinkle": "抗老",
    "dark_spot": "美白", "peeling": "修護",
}

def get_skin_context(user_id: str, purpose: str = "product_recommendation") -> dict | None:
    """回傳 {raw, concern_hints, risk_flags, trend_note} 或 None"""
    try:
        from database.cosmetic_db_router import db_router as db
        from tools.agent.tracking.export_skin_context_tool import export_skin_context_tool

        # schema 防禦式取得
        data = None
        try:
            from schemas.tracking_schema import ExportSkinContextInput
            data = ExportSkinContextInput(user_id=user_id, purpose=purpose, period_days=90)
        except Exception:
            from types import SimpleNamespace
            data = SimpleNamespace(user_id=user_id, purpose=purpose, period_days=90)

        result = export_skin_context_tool(db, data)
        if not result or not result.get("ok"):
            return None
        ctx = result.get("skin_context", {})
        profile = ctx.get("user_skin_profile", {}) or {}

        # 萃取商品排序可用訊號
        signals = profile.get("current_skin_signals", {}) or {}
        trends  = profile.get("recent_trends", []) or []

        concern_hints, risk_flags = [], []
        for cond in list(signals.keys()) + [t.get("condition", "") for t in trends]:
            zh = _CONDITION_TO_CONCERN.get(str(cond))
            if zh and zh not in concern_hints:
                concern_hints.append(zh)
        for t in trends:
            if t.get("trend") in ("increasing", "frequently_reported"):
                risk_flags.append(f"{t.get('condition','')}_{t.get('trend','')}")

        print(f"🧴 [SkinProductBridge] user={user_id} → concern_hints={concern_hints}, risk_flags={risk_flags}")
        return {
            "raw": ctx,
            "concern_hints": concern_hints,   # 併入 concern 匹配
            "risk_flags":    risk_flags,      # 警告權重加重
            "trend_note":    "、".join(risk_flags[:2]) if risk_flags else "",
        }
    except Exception as e:
        print(f"ℹ️ [SkinProductBridge] 無膚況 context（{e}）")
        return None


if __name__ == '__main__':
    print("=== SkinProductBridge 測試（user_001 有 17 筆紀錄）===")
    ctx = get_skin_context("user_001")
    if ctx:
        print(f"concern_hints : {ctx['concern_hints']}")
        print(f"risk_flags    : {ctx['risk_flags']}")
        print(f"raw keys      : {list(ctx['raw'].keys())}")
    else:
        print("回傳 None")
    print("\n=== 無紀錄使用者 ===")
    print(get_skin_context("no_such_user_xyz"))
