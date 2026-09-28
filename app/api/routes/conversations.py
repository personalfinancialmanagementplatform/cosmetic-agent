"""HTTP routes for conversation lifecycle and history."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.services.conversation_service import ConversationService


class ConversationCreateRequest(BaseModel):
    user_id: str


class ConversationRenameRequest(BaseModel):
    user_id: str = "anonymous"
    title: str


def create_conversation_router(
    *,
    owner_resolver: Callable[[Request, str], str],
    service: ConversationService,
) -> APIRouter:
    router = APIRouter()

    def require_owner(request: Request, proposed_user_id: str) -> str:
        user_id = owner_resolver(request, proposed_user_id)
        if not user_id or user_id == "anonymous":
            raise HTTPException(status_code=400, detail="缺少登入 user_id")
        return user_id

    @router.get("/api/conversations")
    def list_conversations(request: Request, user_id: str = "anonymous"):
        user_id = require_owner(request, user_id)
        try:
            conversations = service.list(user_id=user_id)
            return {"ok": True, "user_id": user_id, "conversations": conversations}
        except Exception as error:
            raise HTTPException(
                status_code=502,
                detail=f"讀取對話清單失敗：{error}",
            ) from error

    @router.post("/api/conversations")
    async def create_conversation(payload: ConversationCreateRequest, request: Request):
        require_owner(request, payload.user_id)
        return {"ok": True, "conversation": service.create_draft()}

    @router.patch("/api/conversations/{conversation_id}")
    def rename_conversation(
        conversation_id: str,
        payload: ConversationRenameRequest,
        request: Request,
    ):
        user_id = require_owner(request, payload.user_id)
        try:
            conversation = service.rename(
                user_id=user_id,
                conversation_id=conversation_id,
                title=payload.title,
            )
            return {"ok": True, "conversation": conversation}
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except KeyError as error:
            raise HTTPException(status_code=404, detail="找不到指定的對話") from error
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(status_code=502, detail="重新命名失敗") from error

    @router.delete("/api/conversations/{conversation_id}")
    def delete_conversation(
        conversation_id: str,
        request: Request,
        user_id: str = "anonymous",
    ):
        """刪除登入使用者的指定對話。"""
        normalized_user_id = require_owner(request, user_id)
        try:
            normalized_conversation_id = service.delete(
                user_id=normalized_user_id,
                conversation_id=conversation_id,
            )
            return {
                "ok": True,
                "user_id": normalized_user_id,
                "conversation_id": normalized_conversation_id,
                "message": "對話已刪除",
            }
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(
                status_code=502,
                detail=f"刪除 GetZep 對話失敗：{error}",
            ) from error

    @router.get("/api/chat/history")
    def chat_history(
        request: Request,
        user_id: str = "anonymous",
        conversation_id: str = "default",
        lastn: int = 100,
    ):
        user_id = require_owner(request, user_id)
        try:
            messages, limit = service.history(
                user_id=user_id,
                conversation_id=conversation_id,
                lastn=lastn,
            )
            return {
                "ok": True,
                "user_id": user_id,
                "conversation_id": conversation_id,
                "messages": messages,
                "conversation_limit": limit,
            }
        except Exception as error:
            raise HTTPException(
                status_code=502,
                detail=f"讀取 GetZep 對話失敗：{error}",
            ) from error

    return router
