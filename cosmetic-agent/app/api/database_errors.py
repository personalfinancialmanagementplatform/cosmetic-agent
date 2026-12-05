"""Sanitized temporary database failures; never retry mutations automatically."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from psycopg import OperationalError
import logging

log = logging.getLogger("blink.database")


def register_database_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(OperationalError)
    async def database_unavailable(request: Request, error: OperationalError):
        log.warning("PostgreSQL request unavailable", extra={"error_type": type(error).__name__})
        return JSONResponse(
            status_code=503,
            content={"detail": "資料庫暫時無法使用，請稍後再試"},
            headers={"Cache-Control": "no-store"},
        )
