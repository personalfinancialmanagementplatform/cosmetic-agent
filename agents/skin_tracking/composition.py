"""Skin Tracking 的設定與依賴組裝，不負責掛載 Root 或全域 application。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from agents.skin_tracking.extraction import (
    DEFAULT_ENV_FILE,
    DEFAULT_EXTRACTION_MODEL,
    OpenAISkinExtractor,
    SkinExtractionProvider,
)
from agents.skin_tracking.service import SkinRecordService, SkinTrackingService
from agents.skin_tracking.session_store import SkinSessionStore
from agents.skin_tracking.tracking_agent import ChatModel, SkinRecordRepository, SkinTrackingAgent
from tools.agent.tracking.skin_record_tool import SkinRecordStore


class SkinTrackingConfigurationError(RuntimeError):
    """Raised when Skin Tracking cannot be assembled from local configuration."""


@dataclass(frozen=True)
class SkinTrackingSettings:
    """Skin Tracking 專用設定；密鑰欄位不會出現在 repr 或 log。"""

    openai_api_key: str = field(repr=False)
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str = field(repr=False)
    extraction_model: str = DEFAULT_EXTRACTION_MODEL
    session_ttl_seconds: int = 3600

    @classmethod
    def from_env_file(
        cls,
        env_file: str | Path | None = DEFAULT_ENV_FILE,
        *,
        environ: Mapping[str, str] | None = None,
    ) -> "SkinTrackingSettings":
        """Read dotenv values without mutating os.environ; runtime values take priority."""
        keys = {
            "OPENAI_API_KEY",
            "NEO4J_URI",
            "NEO4J_USER",
            "NEO4J_PASSWORD",
            "OPENAI_SKIN_TRACKING_MODEL",
            "SKIN_TRACKING_SESSION_TTL_SECONDS",
        }
        values: dict[str, str] = {}

        # dotenv_values is intentionally read-only, unlike load_dotenv().
        if env_file is not None:
            try:
                from dotenv import dotenv_values
            except ImportError as exc:
                raise SkinTrackingConfigurationError(
                    "Reading a Skin Tracking env file requires python-dotenv."
                ) from exc
            values.update(
                {
                    key: value
                    for key, value in dotenv_values(env_file).items()
                    if key in keys and isinstance(value, str)
                }
            )

        runtime_values = os.environ if environ is None else environ
        values.update(
            {
                key: runtime_values[key]
                for key in keys
                if key in runtime_values
            }
        )

        required = ("OPENAI_API_KEY", "NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")
        missing = [name for name in required if not values.get(name, "").strip()]
        if missing:
            raise SkinTrackingConfigurationError(
                "Missing Skin Tracking settings: " + ", ".join(missing)
            )

        ttl_name = "SKIN_TRACKING_SESSION_TTL_SECONDS"
        try:
            ttl_seconds = int(values.get(ttl_name, "3600"))
            if ttl_seconds <= 0:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise SkinTrackingConfigurationError(
                f"{ttl_name} must be a positive integer."
            ) from exc

        return cls(
            openai_api_key=values["OPENAI_API_KEY"].strip(),
            neo4j_uri=values["NEO4J_URI"].strip(),
            neo4j_user=values["NEO4J_USER"].strip(),
            neo4j_password=values["NEO4J_PASSWORD"].strip(),
            extraction_model=(
                values.get("OPENAI_SKIN_TRACKING_MODEL", "").strip()
                or DEFAULT_EXTRACTION_MODEL
            ),
            session_ttl_seconds=ttl_seconds,
        )


@dataclass
class SkinTrackingComponents:
    """A single runtime bundle shared by HTTP dependencies for the process lifetime."""

    extractor: SkinExtractionProvider
    store: SkinRecordRepository
    sessions: SkinSessionStore
    agent: SkinTrackingAgent
    tracking_service: SkinTrackingService
    record_service: SkinRecordService
    owns_store: bool = field(default=False, repr=False)

    def health(self) -> dict[str, Any]:
        """Verify only driver connectivity; never call the model, CRUD, or schema DDL."""
        dependencies = {
            "extractor": {
                "status": "configured",
                "model": getattr(self.extractor, "model", "unknown"),
            },
            "neo4j": {"status": "reachable"},
            "sessions": {"status": "ready", "backend": "memory"},
        }
        try:
            verify = getattr(self.store, "verify_connectivity")
            verify()
        except Exception:
            # Provider exceptions can contain a URI or auth details, so health stays generic.
            dependencies["neo4j"] = {"status": "unreachable"}
            return {"status": "not_ready", "dependencies": dependencies}
        return {"status": "ready", "dependencies": dependencies}

    def close(self) -> None:
        """Close only resources created by build_skin_tracking()."""
        if self.owns_store:
            self.store.close()


def assemble_skin_tracking(
    extractor: SkinExtractionProvider,
    store: SkinRecordRepository,
    *,
    sessions: SkinSessionStore | None = None,
    report_model: ChatModel | None = None,
    session_ttl_seconds: int = 3600,
    owns_store: bool = False,
) -> SkinTrackingComponents:
    """Pure dependency wiring for tests or an existing application container."""
    session_store = sessions or SkinSessionStore(ttl_seconds=session_ttl_seconds)
    agent = SkinTrackingAgent(extractor, store, report_model=report_model)
    return SkinTrackingComponents(
        extractor=extractor,
        store=store,
        sessions=session_store,
        agent=agent,
        tracking_service=SkinTrackingService(agent, session_store),
        record_service=SkinRecordService(store, llm=report_model),
        owns_store=owns_store,
    )


def build_skin_tracking(
    settings: SkinTrackingSettings,
    *,
    report_model: ChatModel | None = None,
) -> SkinTrackingComponents:
    """Create production adapters without calling external services or changing schema."""
    extractor = OpenAISkinExtractor(
        api_key=settings.openai_api_key,
        model=settings.extraction_model,
        env_file=None,
    )
    store = SkinRecordStore(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
    )
    try:
        return assemble_skin_tracking(
            extractor,
            store,
            report_model=report_model,
            session_ttl_seconds=settings.session_ttl_seconds,
            owns_store=True,
        )
    except Exception:
        store.close()
        raise


def build_skin_tracking_from_env(
    env_file: str | Path | None = DEFAULT_ENV_FILE,
    *,
    report_model: ChatModel | None = None,
) -> SkinTrackingComponents:
    """Convenience entrypoint for the future application startup integration."""
    settings = SkinTrackingSettings.from_env_file(env_file)
    return build_skin_tracking(settings, report_model=report_model)
