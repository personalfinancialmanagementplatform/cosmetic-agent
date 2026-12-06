"""Bounded loopback client for the existing ephemeral photo service."""
from __future__ import annotations

import os
from urllib.parse import urlsplit

import requests

from app.services.agent_harness import bounded_timeout
from app.services.mcp_contracts import PHOTO, ContractError, validate_output


class PhotoServiceError(RuntimeError):
    def __init__(self, code, status=503):
        super().__init__(code)
        self.code, self.status = code, status


class SkinPhotoClient:
    def __init__(self, base_url=None, session=None):
        self.base_url = (base_url or os.getenv("SKIN_PHOTO_SERVICE_URL", "http://127.0.0.1:8025")).rstrip("/")
        parsed = urlsplit(self.base_url)
        if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}
                or parsed.port != 8025 or parsed.path or parsed.query or parsed.fragment
                or parsed.username or parsed.password):
            raise ValueError("invalid_photo_service_url")
        self.session = session or requests.Session()
        if session is None:
            self.session.trust_env = False

    def health(self):
        try:
            response = self.session.get(self.base_url + "/health", timeout=2, allow_redirects=False)
            if response.status_code != 200:
                return {"ready": False}
            body = response.json()
            return {"ready": body.get("ready") is True, "busy": body.get("busy") is True}
        except (requests.RequestException, ValueError, AttributeError):
            return {"ready": False}

    def analyze(self, image_base64, note):
        try:
            response = self.session.post(self.base_url + "/analyze",
                json={**({"sample": True} if image_base64 is None else {"image_base64": image_base64}), "note": note},
                timeout=bounded_timeout(15.0), allow_redirects=False)
            if response.status_code != 200:
                status = response.status_code if response.status_code in {400, 413, 429} else 503
                code = {400: "invalid_image", 413: "image_too_large", 429: "photo_service_busy"}.get(status, "photo_service_unavailable")
                raise PhotoServiceError(code, status)
            body = response.json()
            if not isinstance(body, dict):
                raise PhotoServiceError("invalid_photo_result")
            # Allowlist public fields; never turn an unsafe/invalid model result
            # into a successful envelope merely by overwriting its flags.
            body = {key: value for key, value in body.items() if key in PHOTO["properties"]}
            try:
                validate_output("photo.observe", body)
            except ContractError:
                raise PhotoServiceError("invalid_photo_result") from None
            return body
        except requests.RequestException:
            raise PhotoServiceError("photo_service_unavailable") from None
        except ValueError:
            raise PhotoServiceError("invalid_photo_result") from None

    def close(self):
        self.session.close()
