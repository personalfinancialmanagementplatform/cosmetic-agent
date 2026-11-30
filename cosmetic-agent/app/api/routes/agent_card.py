"""Public A2A Agent Card discovery endpoint."""

from __future__ import annotations

import os

from fastapi import APIRouter, Request

from app.services.a2a_catalog import build_agent_card


def create_agent_card_router() -> APIRouter:
    router = APIRouter(tags=["a2a"])

    @router.get("/.well-known/agent-card.json")
    def get_agent_card(request: Request) -> dict:
        service_url = os.getenv("A2A_PUBLIC_URL", "").strip()
        if not service_url:
            service_url = str(request.base_url).rstrip("/")
        version = os.getenv("A2A_AGENT_VERSION", "1.0.0").strip() or "1.0.0"
        return build_agent_card(service_url=service_url, version=version)

    return router
