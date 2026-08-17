"""Skin Tracking 組裝層測試；不連 OpenAI，也不讀寫真實 Neo4j。"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agents.skin_tracking.composition import (
    SkinTrackingConfigurationError,
    SkinTrackingSettings,
    assemble_skin_tracking,
    build_skin_tracking,
)
from agents.skin_tracking.session_store import SkinSessionStore


class FakeExtractor:
    """只記錄是否被呼叫，避免 health check 意外耗用模型 API。"""

    model = "test-terra"

    def __init__(self):
        self.extract_calls = 0

    def extract(self, _message, *, today):
        self.extract_calls += 1
        raise AssertionError("composition/health must not call the extraction model")


class FakeStore:
    """隔離資料庫副作用，並追蹤組裝與 health 實際碰了哪些方法。"""

    def __init__(self, health_error: Exception | None = None):
        self.health_error = health_error
        self.verify_calls = 0
        self.schema_calls = 0
        self.close_calls = 0
        self.crud_calls = 0

    def verify_connectivity(self):
        self.verify_calls += 1
        if self.health_error:
            raise self.health_error

    def init_schema(self):
        self.schema_calls += 1

    def create(self, *_args, **_kwargs):
        self.crud_calls += 1
        raise AssertionError("composition/health must not write records")

    def query(self, *_args, **_kwargs):
        self.crud_calls += 1
        raise AssertionError("composition/health must not query records")

    def update(self, *_args, **_kwargs):
        self.crud_calls += 1
        raise AssertionError("composition/health must not update records")

    def delete(self, *_args, **_kwargs):
        self.crud_calls += 1
        raise AssertionError("composition/health must not delete records")

    def close(self):
        self.close_calls += 1


def test_settings_use_environment_override_and_hide_secrets():
    with TemporaryDirectory() as temp_dir:
        env_file = Path(temp_dir) / ".env"
        env_file.write_text(
            "OPENAI_API_KEY=file-openai\n"
            "NEO4J_URI=neo4j+s://file.example\n"
            "NEO4J_USER=file-user\n"
            "NEO4J_PASSWORD=file-password\n"
            "SKIN_TRACKING_SESSION_TTL_SECONDS=120\n",
            encoding="utf-8",
        )
        settings = SkinTrackingSettings.from_env_file(
            env_file,
            environ={
                "OPENAI_API_KEY": "runtime-openai",
                "NEO4J_PASSWORD": "runtime-password",
                "OPENAI_SKIN_TRACKING_MODEL": "runtime-terra",
            },
        )

    assert settings.openai_api_key == "runtime-openai"
    assert settings.neo4j_uri == "neo4j+s://file.example"
    assert settings.neo4j_user == "file-user"
    assert settings.neo4j_password == "runtime-password"
    assert settings.extraction_model == "runtime-terra"
    assert settings.session_ttl_seconds == 120
    assert "runtime-openai" not in repr(settings)
    assert "runtime-password" not in repr(settings)


def test_settings_report_only_missing_variable_names():
    try:
        SkinTrackingSettings.from_env_file(None, environ={})
        raise AssertionError("missing settings must fail")
    except SkinTrackingConfigurationError as exc:
        message = str(exc)

    for name in ("OPENAI_API_KEY", "NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"):
        assert name in message
    assert "sk-" not in message
    assert "neo4j+s://" not in message


def test_assembly_has_no_automatic_external_side_effects():
    extractor = FakeExtractor()
    store = FakeStore()
    sessions = SkinSessionStore(ttl_seconds=90)

    components = assemble_skin_tracking(extractor, store, sessions=sessions)

    assert components.extractor is extractor
    assert components.store is store
    assert components.sessions is sessions
    assert components.tracking_service.agent is components.agent
    assert components.record_service.store is store
    assert extractor.extract_calls == 0
    assert store.verify_calls == 0
    assert store.schema_calls == 0
    assert store.crud_calls == 0


def test_health_is_read_only_and_sanitized():
    extractor = FakeExtractor()
    store = FakeStore()
    components = assemble_skin_tracking(extractor, store)

    result = components.health()

    assert result == {
        "status": "ready",
        "dependencies": {
            "extractor": {"status": "configured", "model": "test-terra"},
            "neo4j": {"status": "reachable"},
            "sessions": {"status": "ready", "backend": "memory"},
        },
    }
    assert store.verify_calls == 1
    assert store.schema_calls == 0
    assert store.crud_calls == 0
    assert extractor.extract_calls == 0


def test_health_does_not_expose_database_exception_details():
    secret_error = "password=do-not-leak uri=neo4j+s://secret.example"
    components = assemble_skin_tracking(FakeExtractor(), FakeStore(RuntimeError(secret_error)))

    result = components.health()

    assert result["status"] == "not_ready"
    assert result["dependencies"]["neo4j"] == {"status": "unreachable"}
    assert secret_error not in repr(result)


def test_components_close_only_the_store_it_owns():
    external_store = FakeStore()
    assemble_skin_tracking(FakeExtractor(), external_store).close()
    assert external_store.close_calls == 0

    owned_store = FakeStore()
    assemble_skin_tracking(FakeExtractor(), owned_store, owns_store=True).close()
    assert owned_store.close_calls == 1


def test_build_wires_explicit_credentials_without_running_health_or_schema():
    settings = SkinTrackingSettings(
        openai_api_key="fake-openai",
        neo4j_uri="neo4j+s://fake.example",
        neo4j_user="fake-user",
        neo4j_password="fake-password",
        extraction_model="fake-terra",
        session_ttl_seconds=45,
    )
    extractor = FakeExtractor()
    store = FakeStore()

    with (
        patch("agents.skin_tracking.composition.OpenAISkinExtractor", return_value=extractor) as extractor_type,
        patch("agents.skin_tracking.composition.SkinRecordStore", return_value=store) as store_type,
    ):
        components = build_skin_tracking(settings)

    extractor_type.assert_called_once_with(
        api_key="fake-openai",
        model="fake-terra",
        env_file=None,
    )
    store_type.assert_called_once_with(
        uri="neo4j+s://fake.example",
        user="fake-user",
        password="fake-password",
    )
    assert components.sessions.ttl_seconds == 45
    assert store.verify_calls == 0
    assert store.schema_calls == 0
    assert store.crud_calls == 0
    components.close()
    assert store.close_calls == 1


def test_same_session_id_is_isolated_between_users():
    sessions = SkinSessionStore()
    sessions.put("shared-session", "user-a", {"owner": "a"}, {"reply": "a"})
    sessions.put("shared-session", "user-b", {"owner": "b"}, {"reply": "b"})

    assert sessions.get("shared-session", "user-a").state == {"owner": "a"}
    assert sessions.get("shared-session", "user-b").state == {"owner": "b"}


if __name__ == "__main__":
    test_settings_use_environment_override_and_hide_secrets()
    test_settings_report_only_missing_variable_names()
    test_assembly_has_no_automatic_external_side_effects()
    test_health_is_read_only_and_sanitized()
    test_health_does_not_expose_database_exception_details()
    test_components_close_only_the_store_it_owns()
    test_build_wires_explicit_credentials_without_running_health_or_schema()
    test_same_session_id_is_isolated_between_users()
    print("Skin Tracking composition tests passed")
