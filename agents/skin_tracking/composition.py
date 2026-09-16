"""Skin Tracking 的設定與依賴組裝，不負責掛載 Root 或全域 application。"""
from __future__ import annotations

import os
import hashlib
import json
import threading
from collections import OrderedDict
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


class OpenAISkinReportModel:
    """Fast Terra adapter used only for the professional skin-report narrative."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gpt-5.6-terra",
        timeout_seconds: float = 8.0,
        client: Any | None = None,
        cache_size: int = 128,
    ):
        self.model = model
        self.cache_size = max(1, cache_size)
        self._cache: OrderedDict[str, str] = OrderedDict()
        self._cache_lock = threading.Lock()
        if client is not None:
            self._client = client
            return

        try:
            from openai import OpenAI

            # Report loading must never inherit the SDK's automatic retry delay.
            # If Terra is temporarily unavailable, the report tool immediately
            # uses its evidence-based deterministic fallback.
            self._client = OpenAI(
                api_key=api_key,
                timeout=timeout_seconds,
                max_retries=0,
            )
        except ImportError as exc:
            raise SkinTrackingConfigurationError(
                "The openai Python package is required for Skin Tracking reports."
            ) from exc

    def chat(self, messages: list[dict], **kwargs) -> str:
        """Generate once per unique report input, then serve page revisits from memory."""
        cache_key = hashlib.sha256(
            json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        with self._cache_lock:
            cached = self._cache.get(cache_key)
            if cached is not None:
                self._cache.move_to_end(cache_key)
                return cached

        response = self._client.responses.create(
            model=self.model,
            input=messages,
            reasoning={"effort": "none"},
            max_output_tokens=700,
            store=False,
        )
        result = str(getattr(response, "output_text", "") or "").strip()
        if not result:
            raise RuntimeError(f"{self.model} returned an empty skin report summary")

        with self._cache_lock:
            self._cache[cache_key] = result
            self._cache.move_to_end(cache_key)
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return result


def build_default_terra_report_model(api_key: str) -> OpenAISkinReportModel:
    """Build the dedicated Terra model for the final skin-report interpretation."""
    try:
        timeout_seconds = float(os.getenv("OPENAI_SKIN_REPORT_TIMEOUT_SECONDS", "8"))
        if timeout_seconds <= 0:
            raise ValueError
    except ValueError as exc:
        raise SkinTrackingConfigurationError(
            "OPENAI_SKIN_REPORT_TIMEOUT_SECONDS must be a positive number."
        ) from exc
    return OpenAISkinReportModel(
        api_key=api_key,
        model=os.getenv("OPENAI_SKIN_REPORT_MODEL", "gpt-5.6-terra").strip()
        or "gpt-5.6-terra",
        timeout_seconds=timeout_seconds,
    )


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
    resolved_report_model = (
        report_model or build_default_terra_report_model(settings.openai_api_key)
    )
    from database.postgres.repositories.skin_record import postgres_skin_record_store
    store = postgres_skin_record_store
    try:
        return assemble_skin_tracking(
            extractor,
            store,
            report_model=resolved_report_model,
            session_ttl_seconds=settings.session_ttl_seconds,
            owns_store=False,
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
