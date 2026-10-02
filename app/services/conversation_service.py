"""Conversation business operations shared by HTTP route adapters."""

from __future__ import annotations

import os
from collections.abc import Callable, MutableMapping
from typing import Any
from uuid import uuid4


class ConversationService:
    """Own conversation memory operations without depending on FastAPI."""

    def __init__(
        self,
        *,
        agent_provider: Callable[..., Any],
        normalize_conversation_id: Callable[[str], str],
        sessions: MutableMapping[tuple[str, str], Any],
        conversation_limit_status: Callable[..., dict[str, Any]],
        conversation_limit_policy: Any,
        repository: Any | None = None,
    ) -> None:
        self._agent_provider = agent_provider
        self._normalize_conversation_id = normalize_conversation_id
        self._sessions = sessions
        self._conversation_limit_status = conversation_limit_status
        self._conversation_limit_policy = conversation_limit_policy
        self._repository = repository

    def list(self, *, user_id: str) -> list[dict[str, Any]]:
        if self._repository is not None:
            return self._repository.list(user_id=user_id)
        agent = self._agent_provider(user_id=user_id, conversation_id="default")
        return agent.memory.list_conversations()

    @staticmethod
    def create_draft() -> dict[str, str]:
        return {"conversation_id": uuid4().hex, "title": "新對話"}

    def rename(self, *, user_id: str, conversation_id: str, title: str) -> dict[str, Any]:
        normalized_id = self._normalize_conversation_id(conversation_id)
        agent = self._agent_provider(user_id=user_id, conversation_id=normalized_id)
        return agent.memory.rename_conversation(conversation_id, title)

    def delete(self, *, user_id: str, conversation_id: str) -> str:
        normalized_id = self._normalize_conversation_id(conversation_id)
        agent = self._agent_provider(user_id=user_id, conversation_id=normalized_id)
        agent.memory.delete_conversation(normalized_id)
        self._sessions.pop((user_id, normalized_id), None)
        if os.getenv("AUTH_STORAGE_BACKEND", "neo4j").strip().lower() == "postgres":
            from database.postgres.repositories.conversation import (
                postgres_conversation_repository,
            )

            postgres_conversation_repository.delete(
                user_id=user_id,
                conversation_id=normalized_id,
            )
        return normalized_id

    def history(
        self,
        *,
        user_id: str,
        conversation_id: str,
        lastn: int,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if self._repository is not None:
            messages = self._repository.history(
                user_id=user_id,
                conversation_id=conversation_id,
                lastn=lastn,
            )
        else:
            agent = self._agent_provider(
                user_id=user_id,
                conversation_id=conversation_id,
            )
            messages = agent.memory.get_history(lastn=lastn)
        limit = self._conversation_limit_status(
            messages,
            policy=self._conversation_limit_policy,
        )
        return messages, limit
