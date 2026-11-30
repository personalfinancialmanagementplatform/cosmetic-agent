from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.agent_card import create_agent_card_router


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(create_agent_card_router())
    return TestClient(app)


def test_agent_card_is_public_valid_json(monkeypatch) -> None:
    monkeypatch.setenv("A2A_PUBLIC_URL", "https://api.blinkai.tw/")
    response = _client().get("/.well-known/agent-card.json")

    assert response.status_code == 200
    card = response.json()
    assert card["name"] == "BLINK AI Beauty Companion Root Agent"
    assert card["url"] == "https://api.blinkai.tw"
    assert card["capabilities"] == {
        "streaming": True,
        "pushNotifications": False,
    }
    assert card["metadata"]["medicalDiagnosis"] is False
    assert card["metadata"]["imageConfidenceThreshold"] == 0.75
    assert {skill["id"] for skill in card["skills"]} >= {
        "product_recommendation",
        "ingredient_risk_check",
        "skin_photo_observation",
    }


def test_agent_card_uses_request_origin_when_public_url_is_unset(monkeypatch) -> None:
    monkeypatch.delenv("A2A_PUBLIC_URL", raising=False)
    card = _client().get("/.well-known/agent-card.json").json()
    assert card["url"] == "http://testserver"
