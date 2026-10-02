from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.observability import install_observability


def _build_app(*, ready: bool = True) -> FastAPI:
    app = FastAPI()
    install_observability(
        app,
        readiness_checks={"dependency": lambda: ready},
    )
    return app


def test_livez_and_readyz_include_release(monkeypatch):
    monkeypatch.setenv("APP_RELEASE", "staging-test-release")
    with TestClient(_build_app()) as client:
        live = client.get("/livez")
        ready = client.get("/readyz")

    assert live.status_code == 200
    assert live.headers["x-app-release"] == "staging-test-release"
    assert ready.status_code == 200
    assert ready.json()["release"] == "staging-test-release"


def test_readyz_returns_503_for_failed_dependency():
    with TestClient(_build_app(ready=False)) as client:
        response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["dependencies"]["dependency"] == "unavailable"


def test_metrics_is_hidden_from_non_loopback_client(monkeypatch):
    monkeypatch.delenv("METRICS_BEARER_TOKEN", raising=False)
    monkeypatch.setenv("METRICS_ALLOW_LOOPBACK", "1")
    with TestClient(_build_app()) as client:
        response = client.get("/metrics")

    assert response.status_code == 404


def test_metrics_accepts_configured_bearer_token(monkeypatch):
    monkeypatch.setenv("METRICS_BEARER_TOKEN", "test-metrics-token")
    with TestClient(_build_app()) as client:
        response = client.get(
            "/metrics",
            headers={"Authorization": "Bearer test-metrics-token"},
        )

    assert response.status_code == 200
    assert "blink_http_requests_total" in response.text
