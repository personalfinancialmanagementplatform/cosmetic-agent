"""可由主 application 掛載的 Skin Tracking APIRouter；不修改 Root 或全域 app 設定。"""
from __future__ import annotations

from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from agents.skin_tracking.service import SkinRecordService, SkinTrackingService
from schemas.tracking_schema import Issue, Zone


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=1, max_length=128)


class UpdateRecordRequest(BaseModel):
    issue: Optional[Issue] = None
    severity: Optional[int] = Field(None, ge=1, le=5)
    zone: Optional[Zone] = None
    onset_date: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=0)
    note: Optional[str] = None
    date: Optional[str] = None


def create_router(
    get_user_id: Callable,
    get_tracking_service: Callable[[], SkinTrackingService],
    get_record_service: Callable[[], SkinRecordService],
) -> APIRouter:
    router = APIRouter(prefix="/api/skin-tracking", tags=["skin-tracking"])

    @router.post("/message")
    def send_message(payload: ChatRequest, user_id: str = Depends(get_user_id)):
        return get_tracking_service().send(user_id, payload.session_id, payload.message.strip())

    @router.get("/sessions/{session_id}")
    def get_session(session_id: str, user_id: str = Depends(get_user_id)):
        result = get_tracking_service().get_session(user_id, session_id)
        if result is None:
            raise HTTPException(status_code=410, detail="Session expired")
        return result

    @router.get("/records")
    def list_records(
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        issue: Optional[str] = None,
        zone: Optional[str] = None,
        user_id: str = Depends(get_user_id),
    ):
        records = get_record_service().list_records(user_id, date_from, date_to, issue, zone)
        return {"records": records}

    @router.patch("/records/{record_id}")
    def update_record(
        record_id: str,
        payload: UpdateRecordRequest,
        user_id: str = Depends(get_user_id),
    ):
        fields = payload.model_dump(mode="json", exclude_none=True)
        if not fields:
            raise HTTPException(status_code=422, detail="No fields to update")
        if not get_record_service().update_record(user_id, record_id, fields):
            raise HTTPException(status_code=404, detail="Skin record not found")
        return {"updated": True, "record_id": record_id}

    @router.delete("/records/{record_id}")
    def delete_record(record_id: str, user_id: str = Depends(get_user_id)):
        if not get_record_service().delete_record(user_id, record_id):
            raise HTTPException(status_code=404, detail="Skin record not found")
        return {"deleted": True, "record_id": record_id}

    @router.get("/reports/current")
    def current_report(
        period_days: int = Query(default=14, ge=5, le=90),
        user_id: str = Depends(get_user_id),
    ):
        return get_record_service().current_report(user_id, period_days)

    return router
