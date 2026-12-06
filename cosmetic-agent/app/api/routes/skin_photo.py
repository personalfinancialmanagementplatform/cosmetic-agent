"""Authenticated bridge to the existing local photo model; never saves images."""
from __future__ import annotations

import base64
import binascii
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.clients.skin_photo_client import SkinPhotoClient, PhotoServiceError
from app.services.agent_harness import DEFAULT_HARNESS, HarnessRejected, trace_failure
from app.services.mcp_registry import DEFAULT_MCP_REGISTRY

MAX_PHOTO_BODY_BYTES = 5 * 1024 * 1024


def public_photo_error(code):
    return {'photo_service_busy': 'busy', 'photo_service_unavailable': 'inference_unavailable',
            'invalid_photo_result': 'inference_unavailable', 'photo_deadline_exceeded': 'inference_unavailable'}.get(code, 'inference_unavailable')



def create_skin_photo_router(*, require_auth_session, client_factory=SkinPhotoClient):
    router = APIRouter(tags=["skin-photo"])

    @router.get("/api/skin-photo")
    async def health():
        def read():
            client = client_factory()
            try:
                return client.health()
            finally:
                client.close()
        try:
            body = await run_in_threadpool(read)
        except Exception:
            body = {"ready": False}
        return JSONResponse(body, status_code=200 if body.get("ready") else 503,
                            headers={"Cache-Control": "no-store"})

    @router.post("/api/skin-photo")
    async def analyze(request: Request):
        # Authentication remains the backend's existing cookie validation.
        account = await run_in_threadpool(require_auth_session, request)
        if not isinstance(account, dict) or not account.get("user_id"):
            raise HTTPException(status_code=401, detail="Authentication required")
        chunks = []; size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_PHOTO_BODY_BYTES:
                return JSONResponse({"error": "image_too_large"}, status_code=413)
            chunks.append(chunk)
        try:
            body = json.loads(b"".join(chunks))
            if not isinstance(body, dict):
                raise ValueError()
            encoded, note = body.get("image_base64"), body.get("note", "")
            sample = body.get("sample") is True
            if not isinstance(note, str) or len(note) > 500:
                raise ValueError()
            if sample:
                # The service owns the public sample. Never forward unused pixels.
                encoded, image = None, None
            else:
                if not isinstance(encoded, str) or not encoded:
                    raise ValueError()
                image = base64.b64decode(encoded, validate=True)
                if not 0 < len(image) <= 3 * 1024 * 1024:
                    return JSONResponse({"error": "image_too_large"}, status_code=413)
        except (ValueError, UnicodeError, binascii.Error):
            return JSONResponse({"error": "invalid_image"}, status_code=400)

        def observe():
            with DEFAULT_HARNESS.turn():
                client = client_factory()
                try:
                    return DEFAULT_MCP_REGISTRY.call(
                        agent_id="skin-observation", server_id="blink-skin-observation", tool_id="photo.observe",
                        # The route bounds the image separately; raw images are
                        # never placed in task metadata/logs or saved to a DB.
                        payload={**({"sample": True} if sample else {"image_size_bytes": len(image)}), "note_length": len(note)},
                        handler=lambda: client.analyze(encoded, note),
                    )
                finally:
                    client.close()
        try:
            result = await run_in_threadpool(observe)
            content = dict(result.output)
            content.update(trace_id=result.trace_id, task_id=result.task_id)
            if result.status == "degraded":
                content.update(status="degraded", error_code=result.error_code,
                               error="inference_unavailable", retryable=True)
            return JSONResponse(content, status_code=503 if result.status == "degraded" else 200,
                                headers={"Cache-Control": "no-store"})
        except PhotoServiceError as error:
            return JSONResponse({"error": public_photo_error(error.code) if error.code not in {"invalid_image", "image_too_large"} else error.code, "error_code": error.code, "retryable": error.status >= 429, **trace_failure(error, operation="photo")}, status_code=error.status,
                                headers={"Cache-Control": "no-store"})
        except HarnessRejected as error:
            return JSONResponse({"error": "inference_unavailable", "error_code": error.code, "status": "degraded", "retryable": True, **trace_failure(error, operation="photo")}, status_code=503)
        except Exception as error:
            return JSONResponse({"error": "inference_unavailable", "error_code": "photo_service_unavailable", "retryable": True, **trace_failure(error, operation="photo")}, status_code=503)

    return router
