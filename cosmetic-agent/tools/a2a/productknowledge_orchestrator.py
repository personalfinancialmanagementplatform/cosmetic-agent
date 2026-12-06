# tools/agent/product_knowledge_orchestrator.py
"""
Product Agent → Knowledge Agent A2A 呼叫層
唯一目的：讓「商品分析結果」再補一層「知識庫安全性驗證」，
完全不修改 product_agent.py、knowledge_sub_agent.py、Root 任何一個既有檔案。

用法：
  原本 Root（或任何呼叫方）如果是這樣呼叫商品分析：
      from agents.product.product_agent import run as product_agent_run
      result = product_agent_run(intent, disliked_ingredients=disliked)

  只要改成呼叫這個新檔案，其餘完全不用動：
      from tools.agent.product_knowledge_orchestrator import run as product_agent_run
      result = product_agent_run(intent, disliked_ingredients=disliked)

  回傳格式跟原本 product_agent_run 完全一樣（products/graph_summary/warnings/
  total_candidates），只是 warnings 裡會多包含知識庫補強查到的風險警告。

測試請見同目錄下 test_product_knowledge_orchestrator.py。
"""

import os
import sys

# 🎯 強制把專案根目錄 /cosmetic-agent 塞進 Python 的搜尋小本本裡
base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if base_path not in sys.path:
    sys.path.insert(0, base_path)
from schemas.intent import IntentParseResult

# 🎯 完全沿用既有的兩個 agent，不做任何修改，純粹當「使用者」去呼叫它們
from agents.product.product_agent import run as product_agent_run
from agents.knowledge.knowledge_sub_agent import run as knowledge_agent_run
from app.services.mcp_registry import DEFAULT_MCP_REGISTRY, MCPToolError
from app.services.agent_harness import mark_degraded
from tools.a2a.product_knowledge_gate import product_knowledge_gate


from dataclasses import dataclass
from app.services.agent_harness import HarnessResult, current_turn_trace_id


@dataclass(frozen=True)
class CheckedProductSafety:
    query: str
    skin_type: str
    result: HarnessResult

    def matches_current_turn(self, intent):
        skin = intent.skin_type.value if intent.skin_type.value != 'unknown' else 'normal'
        return (self.query == intent.raw_query and self.skin_type == skin
                and current_turn_trace_id() is not None
                and self.result.trace_id == current_turn_trace_id())


def check_safety_with_reply(intent, *, session_id, memory_context):
    """One validated risk retrieval supplies both the answer and product warnings."""
    skin = intent.skin_type.value if intent.skin_type.value != 'unknown' else 'normal'
    result = DEFAULT_MCP_REGISTRY.call(
        agent_id='product-recommendation', server_id='blink-ingredient-policy', tool_id='risk.check',
        payload={'query':intent.raw_query, 'skin_type':skin}, handoffs=1,
        handler=lambda: knowledge_agent_run(user_query=intent.raw_query, user_skin_type=skin,
            session_id=session_id, memory_context=memory_context, parsed_intent=intent))
    if result.output.get('status') != 'success':
        mark_degraded('risk_check_unavailable')
        raise RuntimeError('risk_check_unavailable')
    return CheckedProductSafety(intent.raw_query, skin, result)


def _call_knowledge_agent_for_safety(intent: IntentParseResult, checked_safety=None) -> dict:
    """
    商品分析 → 知識庫的 A2A 呼叫本體。
    先問 Gate 要不要問、要問才真的打 API，任何失敗都吞掉、不影響商品分析結果。
    """
    empty_result = {"warnings": [], "ingredient_info": None, "status": "skipped"}
    def failed(code):
        mark_degraded(code)
        return {"warnings": ["成分風險檢查未完成，請稍後再試。"],
                "ingredient_info": None, "status": "degraded", "error_code": code}

    gate_result = product_knowledge_gate.needs_knowledge_agent(intent.raw_query)
    print(f"🧭 [A2A Gate] {gate_result['reason']}")

    reusable = checked_safety is not None and checked_safety.matches_current_turn(intent)
    if not gate_result["decision"] and not reusable:
        print("🧭 [A2A Gate] 判定不需要知識庫，略過這次 A2A 呼叫")
        return empty_result

    skin_type = intent.skin_type.value if intent.skin_type.value != "unknown" else "normal"
    print(f"📞 [A2A] 商品分析呼叫知識庫 Agent，query='{intent.raw_query}', skin_type='{skin_type}'")

    try:
        if reusable:
            mcp_result = checked_safety.result
        else:
            mcp_result = DEFAULT_MCP_REGISTRY.call(
                agent_id="product-recommendation",
                server_id="blink-ingredient-policy",
                tool_id="risk.check",
                payload={
                    "query": intent.raw_query,
                    "skin_type": skin_type,
                },
                handoffs=1,
                handler=lambda: knowledge_agent_run(
                    user_query=intent.raw_query,
                    is_a2a=True,
                    user_skin_type=skin_type,
                ),
            )
        knowledge_result = mcp_result.output
    except MCPToolError as e:
        print(f"❌ [A2A] MCP 安全層拒絕呼叫，略過這次安全性補強：{e}")
        return failed("risk_check_unavailable")
    except Exception as e:
        print(f"❌ [A2A] 呼叫知識庫 Agent 發生例外，略過這次安全性補強：{e}")
        return failed("risk_check_unavailable")

    if not isinstance(knowledge_result, dict):
        return failed("risk_check_invalid_result")
    if knowledge_result.get("status") != "success":
        print(f"⚠️ [A2A] 知識庫 Agent 回傳非 success：{knowledge_result.get('status')}")
        return failed("risk_check_unavailable")

    payload = knowledge_result.get("payload", {})
    if not isinstance(payload, dict):
        return failed("risk_check_invalid_result")
    knowledge_warnings = payload.get("warnings", [])
    if not isinstance(knowledge_warnings, list) or not all(isinstance(w, str) for w in knowledge_warnings):
        return failed("risk_check_invalid_result")
    ingredient_info = payload.get("ingredient_info")

    if knowledge_warnings:
        print(f"🚨 [A2A] 知識庫回報 {len(knowledge_warnings)} 條風險警告")
    else:
        print("✅ [A2A] 知識庫檢查完畢，未發現額外風險")

    return {
        "warnings": knowledge_warnings,
        "ingredient_info": ingredient_info,
        "status": "degraded" if mcp_result.status == "degraded" else "completed",
        "error_code": mcp_result.error_code,
    }


def run(
    intent: IntentParseResult,
    disliked_ingredients: list = None,
    memory_context: str = "",
    preference_context: dict = None,
    excluded_product_ids: list = None,
    checked_safety=None,
) -> dict:
    """
    對外唯一入口，介面跟原本 product_agent_run 完全一致，可直接替換呼叫處。

    流程：
      1. 呼叫原本、未修改的 product_agent_run()，取得商品搜尋結果
      2. 呼叫知識庫 Agent 做補強安全性驗證（A2A，is_a2a=True）
      3. 合併兩邊的 warnings，回傳
    """
    # Step 1：原封不動呼叫既有的商品分析 Agent
    product_result = product_agent_run(
        intent,
        disliked_ingredients=disliked_ingredients,
        memory_context=memory_context,
        preference_context=preference_context,
        excluded_product_ids=excluded_product_ids,
    )

    # Step 2：A2A 呼叫知識庫 Agent 做補強驗證
    knowledge_safety = _call_knowledge_agent_for_safety(intent, checked_safety=checked_safety)
    knowledge_warnings = knowledge_safety.get("warnings", [])

    # Step 3：合併 warnings（去重），其餘欄位維持商品分析原本的結果
    merged_warnings = list(dict.fromkeys(
        list(product_result.get("warnings", [])) + knowledge_warnings
    ))

    return {
        **product_result,
        **({"status": "degraded", "error_code": knowledge_safety.get("error_code"), "retryable": True}
           if knowledge_safety.get("status") == "degraded" else {}),
        "safety_check_status": knowledge_safety.get("status", "skipped"),
        "warnings": merged_warnings,
        # 額外附加知識庫查到的成分資訊，方便上層需要時引用；
        # 不影響原本欄位結構，舊的呼叫方就算不知道這個新欄位也不會壞
        "knowledge_ingredient_info": knowledge_safety.get("ingredient_info"),
    }
