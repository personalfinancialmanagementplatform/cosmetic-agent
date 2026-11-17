import base64

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.routes import skin_photo


@pytest.fixture
def client(monkeypatch):
    async def model_request(path, payload=None):
        if path == "health":
            return 200, {"ready": True, "busy": False, "warmup_complete": True}
        return 200, {
            "status": "needs_confirmation",
            "observation": {
                "image_scope": "face",
                "observations": [{"tag": "redness", "region": "cheek", "evidence": "局部泛紅"}],
                "limitations": ["僅整理照片可見特徵"],
                "follow_up_question": "最近有不適嗎？",
            },
        }

    monkeypatch.setattr(skin_photo, "_model_request", model_request)
    app = FastAPI()

    def require_auth(request):
        if request.cookies.get("blink_session") != "valid":
            raise HTTPException(status_code=401, detail={"code": "login_required"})
        return {"user_id": "member-1"}

    app.include_router(
        skin_photo.create_skin_photo_router(
            require_auth_session=require_auth,
            trusted_origins={"https://www.blinkai.tw"},
        )
    )
    return TestClient(app)


def test_health_returns_only_model_readiness(client):
    response = client.get("/api/skin-photo")
    assert response.status_code == 200
    assert response.json() == {"ready": True, "busy": False}
    assert response.headers["cache-control"] == "no-store"


def test_model_url_must_use_loopback(monkeypatch):
    monkeypatch.setenv("PHOTO_MODEL_BASE_URL", "http://example.com:8025")
    assert skin_photo._model_origin() is None
    monkeypatch.setenv("PHOTO_MODEL_BASE_URL", "http://127.0.0.1:8025")
    assert skin_photo._model_origin() == "http://127.0.0.1:8025"


def test_post_requires_trusted_origin_and_authenticated_session(client):
    payload = {"image_base64": base64.b64encode(b"photo").decode()}
    assert client.post("/api/skin-photo", json=payload).status_code == 403
    assert client.post(
        "/api/skin-photo",
        json=payload,
        headers={"Origin": "https://evil.example"},
        cookies={"blink_session": "valid"},
    ).status_code == 403
    assert client.post(
        "/api/skin-photo",
        json=payload,
        headers={"Origin": "https://www.blinkai.tw"},
    ).status_code == 401


def test_post_forwards_valid_photo_and_returns_safe_report(client):
    response = client.post(
        "/api/skin-photo",
        json={"image_base64": base64.b64encode(b"photo").decode(), "note": "不舒服"},
        headers={"Origin": "https://www.blinkai.tw"},
        cookies={"blink_session": "valid"},
    )
    assert response.status_code == 200
    assert response.json()["source"] == "experimental_vlm"
    assert response.json()["requires_user_confirmation"] is True
    assert response.json()["eligible_for_auto_save"] is False
    assert response.json()["observation"]["observations"] == [
        {"tag": "redness", "region": "cheek", "evidence": "局部泛紅"}
    ]


def test_post_rejects_invalid_base64(client):
    response = client.post(
        "/api/skin-photo",
        json={"image_base64": "not base64!"},
        headers={"Origin": "https://www.blinkai.tw"},
        cookies={"blink_session": "valid"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_image"


def test_post_rejects_non_string_note(client):
    response = client.post(
        "/api/skin-photo",
        json={"image_base64": base64.b64encode(b"photo").decode(), "note": ["not", "text"]},
        headers={"Origin": "https://www.blinkai.tw"},
        cookies={"blink_session": "valid"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_request"


def test_report_rejects_unsafe_model_output(client, monkeypatch):
    async def bad_model_request(_path, _payload=None):
        return 200, {
            "status": "needs_confirmation",
            "observation": {
                "image_scope": "face",
                "observations": [{"tag": "unknown", "region": "cheek", "evidence": "text"}],
                "limitations": ["限於照片觀察"],
                "follow_up_question": "",
            },
        }

    monkeypatch.setattr(skin_photo, "_model_request", bad_model_request)
    response = client.post(
        "/api/skin-photo",
        json={"image_base64": base64.b64encode(b"photo").decode()},
        headers={"Origin": "https://www.blinkai.tw"},
        cookies={"blink_session": "valid"},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "inference_unavailable"
