from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.schemas.chat import ChatRequest, normalize_conversation_id
from core.observability import observe_pipeline_stage


@dataclass(frozen=True)
class ChatRouteDependencies:
    chat_user_id: Any
    begin_chat_security: Any
    get_agent_with_profile: Any
    enforce_conversation_limit: Any
    guard_conversation_creation: Any
    reserve_chat_ticket: Any
    wait_for_chat_ticket: Any
    completed_conversation_limit: Any
    finish_chat_security: Any
    stage_to_route: Any
    get_agent: Any


def create_chat_router(deps: ChatRouteDependencies) -> APIRouter:
    router = APIRouter()

    def _encode_sse(event: str, payload: dict) -> str:
        return (
            f"event: {event}\n"
            f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
        )


    async def _release_stream_resources_when_done(producer, ticket, guard_ticket) -> None:
        """Keep limits held while a disconnected client's sync model call finishes."""
        try:
            await producer
        except BaseException:
            pass
        finally:
            await ticket.release()
            await deps.finish_chat_security(guard_ticket)


    @router.post("/api/v1/chat")
    async def chat(
        req: ChatRequest,
        request: Request,
    ):
        user_id = deps.chat_user_id(request, req.uid)
        guard_ticket = await deps.begin_chat_security(request, req, user_id)
        ticket = None
        try:
            agent = deps.get_agent_with_profile(
                user_id=user_id,
                conversation_id=req.cid,
            )
            history_for_limit = await deps.enforce_conversation_limit(
                agent=agent,
                request=request,
                user_id=user_id,
                incoming_message=req.message,
            )
            if not history_for_limit:
                await deps.guard_conversation_creation(request, user_id)
            ticket = await deps.reserve_chat_ticket()
            await deps.wait_for_chat_ticket(ticket)
            result = await run_in_threadpool(
                agent.process,
                req.message,
                conversation_flow=req.flow,
                action=req.action,
            )
            if isinstance(result, dict):
                result["conversation_limit"] = deps.completed_conversation_limit(
                    history_for_limit, req.message, result
                )
            return result
        finally:
            if ticket is not None:
                await ticket.release()
            await deps.finish_chat_security(guard_ticket)


    @router.post("/api/chat/message")
    async def chat_message(
        req: ChatRequest,
        request: Request,
    ):
        """
        前端統一聊天入口。

        user_id：
            登入帳號。

        conversation_id：
            目前獨立對話。
        """

        user_id = deps.chat_user_id(request, req.uid)
        conversation_id = normalize_conversation_id(req.cid)

        security_started = time.perf_counter()
        guard_ticket = await deps.begin_chat_security(request, req, user_id)
        observe_pipeline_stage(
            "chat",
            "security_guard",
            security_started,
        )

        ticket = None
        try:
            agent_session_started = time.perf_counter()
            agent = deps.get_agent_with_profile(
                user_id=user_id,
                conversation_id=conversation_id,
            )
            observe_pipeline_stage(
                "chat",
                "agent_session",
                agent_session_started,
            )

            conversation_limit_started = time.perf_counter()
            history_for_limit = await deps.enforce_conversation_limit(
                agent=agent,
                request=request,
                user_id=user_id,
                incoming_message=req.message,
            )
            if not history_for_limit:
                await deps.guard_conversation_creation(request, user_id)
            observe_pipeline_stage(
                "chat",
                "conversation_limit",
                conversation_limit_started,
            )

            admission_started = time.perf_counter()
            ticket = await deps.reserve_chat_ticket()
            observe_pipeline_stage(
                "chat",
                "admission_reserve",
                admission_started,
            )
            await deps.wait_for_chat_ticket(ticket)
            if req.flow == "skin_consult":
                result = await run_in_threadpool(
                    agent.process,
                    f"__knowledge_consult__:{req.message}",
                    conversation_flow=req.flow,
                    action=req.action,
                )
            else:
                result = await run_in_threadpool(
                    agent.process,
                    req.message,
                    conversation_flow=req.flow,
                    action=req.action,
                )
        finally:
            if ticket is not None:
                await ticket.release()
            await deps.finish_chat_security(guard_ticket)

        if isinstance(result, dict):
            result["conversation_limit"] = deps.completed_conversation_limit(
                history_for_limit, req.message, result
            )
        if isinstance(
            result.get("reply"),
            str,
        ):
            result["reply"] = (
                result["reply"]
                .replace(
                    "**",
                    "",
                )
            )

        result["route"] = (
            req.flow
            if req.flow in {
                "product_search",
                "skin_record",
                "skin_consult",
            }
            else result.get("route")
            or deps.stage_to_route(
                result.get("stage", "")
            )
        )

        result["sessionId"] = (
            conversation_id
        )

        result["conversationId"] = (
            conversation_id
        )

        return result


    @router.post("/api/chat/message/stream")
    async def chat_message_stream(
        req: ChatRequest,
        request: Request,
    ):
        """SSE 聊天入口；知識諮詢會直接轉送模型文字增量。"""
        user_id = deps.chat_user_id(request, req.uid)
        conversation_id = normalize_conversation_id(req.cid)
        guard_ticket = await deps.begin_chat_security(request, req, user_id)
        try:
            agent = deps.get_agent_with_profile(
                user_id=user_id,
                conversation_id=conversation_id,
            )
            history_for_limit = await deps.enforce_conversation_limit(
                agent=agent,
                request=request,
                user_id=user_id,
                incoming_message=req.message,
            )
            if not history_for_limit:
                await deps.guard_conversation_creation(request, user_id)
            ticket = await deps.reserve_chat_ticket()
        except BaseException:
            await deps.finish_chat_security(guard_ticket)
            raise

        async def event_stream():
            loop = asyncio.get_running_loop()
            producer = None
            events = asyncio.Queue()
            state = {"has_delta": False}

            def _reply_chunks(reply: str):
                """Stream complete deterministic replies by natural blocks, not characters."""
                blocks = [block.strip() for block in reply.split("\n\n") if block.strip()]
                if len(blocks) <= 1:
                    step = 180
                    return [reply[index:index + step] for index in range(0, len(reply), step)]
                return [block + ("\n\n" if index < len(blocks) - 1 else "") for index, block in enumerate(blocks)]

            def on_delta(delta: str) -> None:
                if not delta:
                    return
                state["has_delta"] = True
                loop.call_soon_threadsafe(
                    events.put_nowait,
                    ("delta", {"text": delta}),
                )

            def run_agent() -> dict:
                process_input = (
                    f"__knowledge_consult__:{req.message}"
                    if req.flow == "skin_consult"
                    else req.message
                )
                return agent.process(
                    process_input,
                    conversation_flow=req.flow,
                    action=req.action,
                    on_delta=on_delta if req.flow == "skin_consult" else None,
                )

            async def produce() -> None:
                try:
                    result = await run_in_threadpool(run_agent)
                    if isinstance(result, dict):
                        result["conversation_limit"] = deps.completed_conversation_limit(
                            history_for_limit, req.message, result
                        )
                        if isinstance(result.get("reply"), str):
                            result["reply"] = result["reply"].replace("**", "")
                        result["route"] = (
                            req.flow
                            if req.flow in {
                                "product_search",
                                "skin_record",
                                "skin_consult",
                            }
                            else result.get("route")
                            or deps.stage_to_route(result.get("stage", ""))
                        )
                        result["sessionId"] = conversation_id
                        result["conversationId"] = conversation_id
                        await events.put(("done", result))
                except Exception:
                    await events.put(
                        (
                            "error",
                            {"message": "目前暫時無法完成回覆，請稍後再試。"},
                        )
                    )

            try:
                try:
                    if not ticket.acquired:
                        yield _encode_sse(
                            "status",
                            {"stage": "queued", "message": "目前使用人數較多，已進入排隊…"},
                        )
                    queue_seconds = await deps.wait_for_chat_ticket(ticket)
                except HTTPException as error:
                    yield _encode_sse(
                        "error",
                        {"message": str(error.detail), "retry_after": 5},
                    )
                    return

                yield _encode_sse(
                    "status",
                    {
                        "stage": "processing",
                        "message": "正在整理資料…",
                        "queue_ms": round(queue_seconds * 1000, 2),
                    },
                )
                producer = asyncio.create_task(produce())
                status_index = 0
                progress_messages = (
                    "正在比對商品功效與成分…",
                    "正在依膚況、預算與安全性排序…",
                    "正在整理每項商品的推薦依據…",
                )
                while True:
                    try:
                        event, payload = await asyncio.wait_for(events.get(), timeout=4.0)
                    except asyncio.TimeoutError:
                        yield _encode_sse(
                            "status",
                            {
                                "stage": "product_analysis",
                                "message": progress_messages[status_index % len(progress_messages)],
                            },
                        )
                        status_index += 1
                        continue
                    if event == "done" and not state["has_delta"]:
                        reply = str(payload.get("reply") or "")
                        for chunk in _reply_chunks(reply):
                            state["has_delta"] = True
                            yield _encode_sse("delta", {"text": chunk})
                            await asyncio.sleep(0)
                    yield _encode_sse(event, payload)
                    if event in {"done", "error"}:
                        break
            finally:
                if producer is not None and not producer.done():
                    # run_in_threadpool cannot reliably cancel an already-running
                    # sync SDK call.  Keep both admission and account locks until
                    # it really exits instead of allowing a cost-amplifying retry.
                    asyncio.create_task(
                        _release_stream_resources_when_done(
                            producer,
                            ticket,
                            guard_ticket,
                        )
                    )
                else:
                    await ticket.release()
                    await deps.finish_chat_security(guard_ticket)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )


    @router.post("/api/v1/session/clear")
    def clear_session(
        request: Request,
        user_id: str = "anonymous",
        conversation_id: str = "default",
    ):
        user_id = deps.chat_user_id(request, user_id)
        if (
            not user_id
            or user_id == "anonymous"
        ):
            raise HTTPException(
                status_code=400,
                detail="缺少登入 user_id",
            )

        normalized_conversation_id = (
            normalize_conversation_id(
                conversation_id
            )
        )

        agent = deps.get_agent(
            user_id=user_id,
            conversation_id=
                normalized_conversation_id,
        )

        try:
            agent.memory.clear_thread()

        except Exception as error:
            raise HTTPException(
                status_code=502,
                detail=(
                    "清除 GetZep 對話失敗："
                    f"{error}"
                ),
            )

        agent.state.reset()

        return {
            "ok": True,
            "user_id":
                user_id,

            "conversation_id":
                normalized_conversation_id,

            "message":
                "已清除指定的 GetZep 對話",
        }


    return router
