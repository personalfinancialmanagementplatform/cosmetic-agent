"""Internal skin operations share the Root/request budget; no external MCP authority."""
from functools import wraps
from app.services.agent_harness import DEFAULT_HARNESS, mark_degraded, trace_failure


def run_skin_operation(name, handler):
    context = DEFAULT_HARNESS.create_context(agent_id="skin-tracking",
        metadata={"mcp.server": "skin-internal", "mcp.tool": name})
    return DEFAULT_HARNESS.run(context=context, payload={}, handler=handler).output


class ManagedSkinStore:
    """Apply limits to existing reads/edits/deletes without inventing MCP contracts."""
    def __init__(self, repository):
        self.repository = repository

    def __getattr__(self, name):
        value = getattr(self.repository, name)
        if name not in {"query", "update", "delete", "check_eligibility", "create"}:
            return value
        return lambda *args, **kwargs: run_skin_operation(name, lambda: value(*args, **kwargs))


def skin_turn(function):
    @wraps(function)
    def wrapped(self, user_message, user_id, session=None, initial_draft=None, action=None):
        with DEFAULT_HARNESS.turn() as turn:
            try:
                result = function(self, user_message, user_id, session, initial_draft, action)
            except Exception as error:
                ids = trace_failure(error, operation="skin_tracking")
                mark_degraded(getattr(error, "code", "skin_tracking_unavailable"))
                result = {"reply": "膚況服務暫時無法完成，草稿已保留，請稍後再試。",
                    "stage": "skin_tracking_retry", "done": False, "session": session or {},
                    "quick_replies": [], "cards": [], **ids}
            if turn.remaining() <= 0:
                turn.note("execution_budget_exceeded")
            result["trace_id"] = turn.trace_id
            if turn.errors:
                if turn.last_failed_task_id:
                    result["task_id"] = turn.last_failed_task_id
                result.update(status="degraded", error_code=turn.errors[0], retryable=True)
                if result.get("done") and result.get("records"):
                    notice = "紀錄已儲存，但部分後續處理未完成。"
                else:
                    notice = "部分步驟未完成，請稍後重試；已存的紀錄不會重複新增。"
                result["reply"] = str(result.get("reply") or "") + "\n" + notice
            return result
    return wrapped


def managed_skin_service(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with DEFAULT_HARNESS.turn() as turn:
            result = run_skin_operation(function.__name__, lambda: function(*args, **kwargs))
            if isinstance(result, dict):
                result = dict(result, trace_id=turn.trace_id)
                if turn.errors:
                    result.update(status="degraded", error_code=turn.errors[0], retryable=True)
            return result
    return wrapped


def skin_http(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        from fastapi import HTTPException
        from fastapi.responses import JSONResponse
        from fastapi.encoders import jsonable_encoder
        try:
            with DEFAULT_HARNESS.turn() as turn:
                result = function(*args, **kwargs)
                if turn.errors and isinstance(result, dict):
                    result.update(status="degraded", error_code=turn.errors[0], retryable=True, trace_id=turn.trace_id)
                    if turn.last_failed_task_id:
                        result["task_id"] = turn.last_failed_task_id
            if isinstance(result, dict) and result.get("status") == "degraded":
                if result.get("written") is True:
                    result.update(write_status="committed", retryable=False,
                                  message="紀錄已儲存；部分後續處理未完成，請勿重新新增。")
                return JSONResponse(jsonable_encoder(result), status_code=503, headers={"Cache-Control": "no-store"})
            return result
        except HTTPException:
            raise
        except Exception as error:
            if getattr(error, "code", None) == "record_write_conflict":
                return JSONResponse({"detail": "同一操作編號已用於其他內容，請重新確認。",
                    "error_code": "record_write_conflict", "retryable": False,
                    **trace_failure(error, operation="skin_http")}, status_code=409)
            return JSONResponse({"detail": "膚況服務暫時無法完成，請稍後再試。",
                "error_code": getattr(error, "code", "skin_service_unavailable"), "retryable": True,
                **trace_failure(error, operation="skin_http")}, status_code=503,
                headers={"Cache-Control": "no-store"})
    return wrapped
