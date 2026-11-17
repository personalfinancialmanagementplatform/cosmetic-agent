from __future__ import annotations

import asyncio
import base64
import binascii
import json
import math
import os
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

MAX_BODY_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BASE64_CHARS = 4 * 1024 * 1024
MAX_MODEL_RESPONSE_BYTES = 64 * 1024
_slots = asyncio.Semaphore(1)
_ALLOWED_STATUSES = {"needs_confirmation", "needs_retake", "invalid_model_output"}
_ALLOWED_SCOPES = {"face", "skin_closeup", "non_skin", "uncertain"}
_ALLOWED_TAGS = {"acne_like_bumps", "redness", "dark_marks", "flaking"}
_ALLOWED_REGIONS = {"forehead", "cheek", "nose", "chin", "eye_area", "unknown"}
_UPSTREAM_ERRORS = {
    400: {"invalid_image", "missing_image"},
    413: {"image_too_large"},
    429: {"busy"},
    503: {"model_starting", "inference_unavailable", "sample_unavailable"},
}


def _model_origin() -> str | None:
    value = os.getenv("PHOTO_MODEL_BASE_URL", "http://127.0.0.1:8025").strip()
    try:
        parsed = urlsplit(value)
        port = parsed.port
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username is not None
            or parsed.password is not None
            or (port is not None and not 1 <= port <= 65535)
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return None
        return f"http://{parsed.netloc}"
    except ValueError:
        return None


async def _model_request(path: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    origin = _model_origin()
    if not origin:
        raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
    timeout = httpx.Timeout(90 if payload is not None else 3, connect=3)
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            async with client.stream(
                "POST" if payload is not None else "GET",
                f"{origin}/{path}",
                json=payload,
                headers={"Accept": "application/json"},
            ) as response:
                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
                chunks = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(chunks) + len(chunk) > MAX_MODEL_RESPONSE_BYTES:
                        raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
                    chunks.extend(chunk)
                try:
                    result = json.loads(chunks)
                except (UnicodeDecodeError, json.JSONDecodeError) as error:
                    raise HTTPException(status_code=503, detail={"code": "inference_unavailable"}) from error
                if not isinstance(result, dict):
                    raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
                return response.status_code, result
    except HTTPException:
        raise
    except httpx.HTTPError as error:
        raise HTTPException(status_code=503, detail={"code": "inference_unavailable"}) from error


async def _read_json(request: Request) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise HTTPException(status_code=400, detail={"code": "invalid_request"})
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail={"code": "image_too_large"})
        except ValueError as error:
            raise HTTPException(status_code=400, detail={"code": "invalid_request"}) from error

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail={"code": "image_too_large"})
        body.extend(chunk)
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=400, detail={"code": "invalid_request"}) from error
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail={"code": "invalid_request"})
    return payload


def _public_report(payload: dict[str, Any], sample: bool) -> dict[str, Any]:
    status = payload.get("status")
    if not isinstance(status, str) or status not in _ALLOWED_STATUSES:
        raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
    result: dict[str, Any] = {
        "status": status,
        "source": "experimental_vlm",
        "input_source": "public_sample" if sample else "user_photo",
        "requires_user_confirmation": True,
        "eligible_for_auto_save": False,
        "severity": None,
    }
    inference_seconds = payload.get("inference_seconds")
    if (
        isinstance(inference_seconds, (int, float))
        and not isinstance(inference_seconds, bool)
        and math.isfinite(inference_seconds)
        and inference_seconds >= 0
    ):
        result["inference_seconds"] = inference_seconds
    if status == "invalid_model_output":
        return result

    observation = payload.get("observation")
    if not isinstance(observation, dict):
        raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
    scope = observation.get("image_scope")
    findings = observation.get("observations")
    limitations = observation.get("limitations")
    follow_up = observation.get("follow_up_question")
    if (
        not isinstance(scope, str)
        or scope not in _ALLOWED_SCOPES
        or not isinstance(findings, list)
        or len(findings) > 12
        or not isinstance(limitations, list)
        or len(limitations) > 8
        or not all(isinstance(value, str) and 0 < len(value) <= 240 for value in limitations)
        or not isinstance(follow_up, str)
        or len(follow_up) > 240
    ):
        raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
    is_skin = scope in {"face", "skin_closeup"}
    if (is_skin and (status != "needs_confirmation" or not limitations)) or (
        not is_skin and (status != "needs_retake" or findings)
    ):
        raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})

    safe_findings = []
    for finding in findings:
        if (
            not isinstance(finding, dict)
            or not isinstance(finding.get("tag"), str)
            or finding["tag"] not in _ALLOWED_TAGS
            or not isinstance(finding.get("region"), str)
            or finding["region"] not in _ALLOWED_REGIONS
            or not isinstance(finding.get("evidence"), str)
            or not 0 < len(finding["evidence"]) <= 240
        ):
            raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
        safe_findings.append({key: finding[key] for key in ("tag", "region", "evidence")})

    result["observation"] = {
        "image_scope": scope,
        "observations": safe_findings,
        "limitations": limitations,
        "follow_up_question": follow_up,
    }
    quality = payload.get("quality")
    if isinstance(quality, dict):
        safe_quality: dict[str, Any] = {}
        for key in ("width", "height"):
            value = quality.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and 0 < value <= 25_000_000:
                safe_quality[key] = value
        brightness = quality.get("brightness")
        if (
            isinstance(brightness, (int, float))
            and not isinstance(brightness, bool)
            and math.isfinite(brightness)
            and 0 <= brightness <= 255
        ):
            safe_quality["brightness"] = brightness
        reasons = quality.get("reasons")
        if isinstance(reasons, list):
            safe_quality["reasons"] = [
                value for value in reasons
                if isinstance(value, str) and value in {"too_small", "too_dark", "too_bright", "low_contrast"}
            ]
        result["quality"] = safe_quality
    return result


def create_skin_photo_router(
    *,
    require_auth_session: Callable[..., dict[str, Any]],
    trusted_origins: Iterable[str],
) -> APIRouter:
    router = APIRouter(tags=["skin-photo"])
    allowed_origins = {origin.rstrip("/") for origin in trusted_origins}

    @router.get("/api/skin-photo")
    async def photo_health() -> JSONResponse:
        try:
            status, payload = await _model_request("health")
        except HTTPException:
            return JSONResponse(
                {"ready": False, "error": "inference_unavailable"},
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )
        if status != 200 or not isinstance(payload.get("ready"), bool):
            return JSONResponse(
                {"ready": False, "error": "inference_unavailable"},
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )
        ready = payload["ready"] and payload.get("failed") is not True
        body: dict[str, Any] = {"ready": ready}
        if isinstance(payload.get("busy"), bool):
            body["busy"] = payload["busy"]
        if not ready:
            body["error"] = "inference_unavailable" if payload.get("failed") else "model_starting"
        return JSONResponse(body, status_code=200 if ready else 503, headers={"Cache-Control": "no-store"})

    @router.post("/api/skin-photo")
    async def analyze_photo(request: Request) -> JSONResponse:
        origin = request.headers.get("origin", "").rstrip("/")
        if not origin or origin not in allowed_origins:
            raise HTTPException(status_code=403, detail={"code": "origin_not_allowed"})
        account = require_auth_session(request)
        user_id = account.get("user_id") if isinstance(account, dict) else None
        if not isinstance(user_id, str) or not user_id:
            raise HTTPException(status_code=401, detail={"code": "login_required"})

        payload = await _read_json(request)
        sample = payload.get("sample") is True
        image = payload.get("image_base64")
        if not sample:
            if not isinstance(image, str) or not image:
                raise HTTPException(status_code=400, detail={"code": "missing_image"})
            if len(image) > MAX_IMAGE_BASE64_CHARS:
                raise HTTPException(status_code=413, detail={"code": "image_too_large"})
            try:
                decoded = base64.b64decode(image, validate=True)
            except (binascii.Error, ValueError) as error:
                raise HTTPException(status_code=400, detail={"code": "invalid_image"}) from error
            if not decoded or base64.b64encode(decoded).decode("ascii") != image:
                raise HTTPException(status_code=400, detail={"code": "invalid_image"})

        note = payload.get("note", "")
        if not isinstance(note, str):
            raise HTTPException(status_code=400, detail={"code": "invalid_request"})
        model_payload: dict[str, Any] = {"sample": sample, "note": note[:500]}
        if not sample:
            model_payload["image_base64"] = image

        if _slots.locked():
            raise HTTPException(status_code=429, detail={"code": "busy"})
        await _slots.acquire()
        try:
            try:
                status, result = await _model_request("analyze", model_payload)
            except HTTPException:
                raise
            if status < 200 or status >= 300:
                upstream_error = result.get("error")
                if upstream_error in _UPSTREAM_ERRORS.get(status, set()):
                    raise HTTPException(status_code=status, detail={"code": upstream_error})
                raise HTTPException(status_code=503, detail={"code": "inference_unavailable"})
            return JSONResponse(
                _public_report(result, sample),
                headers={"Cache-Control": "no-store"},
            )
        finally:
            _slots.release()

    return router
