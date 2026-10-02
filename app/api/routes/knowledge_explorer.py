"""Feature-flagged APIs for browsing approved knowledge and simplifying it."""

from __future__ import annotations

from threading import Lock
from typing import Callable

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.services.knowledge_explorer_service import KnowledgeExplorerService, env_enabled


_SERVICE: KnowledgeExplorerService | None = None
_SERVICE_LOCK = Lock()


def _default_service_provider() -> KnowledgeExplorerService:
    global _SERVICE
    if _SERVICE is None:
        with _SERVICE_LOCK:
            if _SERVICE is None:
                _SERVICE = KnowledgeExplorerService()
    return _SERVICE


def _require_feature() -> None:
    if not env_enabled("KNOWLEDGE_GRAPH_ENABLED"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


class ExplainRequest(BaseModel):
    node_id: str = Field(min_length=1, max_length=220)


def create_knowledge_explorer_router(
    service_provider: Callable[[], KnowledgeExplorerService] = _default_service_provider,
) -> APIRouter:
    router = APIRouter(prefix="/api/knowledge", tags=["knowledge-explorer"])

    @router.get("/status")
    async def knowledge_status():
        _require_feature()
        return service_provider().status()

    @router.get("/search")
    async def search_knowledge(
        q: str = Query(min_length=1, max_length=80),
        limit: int = Query(default=12, ge=1, le=30),
    ):
        _require_feature()
        service = service_provider()
        nodes = await run_in_threadpool(service.search, q, limit=limit)
        return {"ok": True, "query": q.strip(), "nodes": nodes}

    @router.get("/explore")
    async def explore_knowledge(
        q: str = Query(min_length=1, max_length=160),
        depth: int = Query(default=1, ge=1, le=2),
        limit: int = Query(default=60, ge=1, le=120),
    ):
        _require_feature()
        service = service_provider()
        graph = await run_in_threadpool(
            service.explore, q, depth=depth, limit=limit
        )
        if graph is None:
            raise HTTPException(status_code=404, detail="Knowledge term not resolved")
        return {"ok": True, **graph}

    @router.get("/nodes/{node_id:path}")
    async def get_knowledge_node(
        node_id: str,
        limit: int = Query(default=18, ge=1, le=30),
    ):
        _require_feature()
        service = service_provider()
        graph = await run_in_threadpool(service.neighborhood, node_id, limit=limit)
        if graph is None:
            raise HTTPException(status_code=404, detail="Knowledge node not found")
        return {"ok": True, **graph}

    @router.post("/explain")
    async def explain_knowledge(payload: ExplainRequest):
        _require_feature()
        result = await service_provider().explain(payload.node_id)
        if result is None:
            raise HTTPException(status_code=404, detail="Knowledge node not found")
        return result

    return router
