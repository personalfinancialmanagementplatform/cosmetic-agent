"""Health endpoints kept free of business and persistence logic."""

from collections.abc import Callable

from fastapi import APIRouter


def create_health_router(session_count: Callable[[], int]) -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get("/api/v1/health")
    def health() -> dict[str, int | str]:
        return {"status": "ok", "sessions": session_count()}

    return router
