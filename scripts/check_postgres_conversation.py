"""Isolated PostgreSQL user-to-Zep mapping test (no external Zep call)."""

from __future__ import annotations

import hashlib

from database.postgres.connection import postgres_connection
from database.postgres.repositories.conversation import PostgresConversationRepository
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository


EMAIL = "codex.conversation@example.invalid"


def cleanup() -> None:
    with postgres_connection() as connection:
        connection.execute(
            "DELETE FROM users WHERE id IN ("
            "SELECT user_id FROM user_emails WHERE lower(email) = %s)",
            (EMAIL,),
        )


cleanup()
try:
    account = PostgresPasswordAuthRepository().register(
        username="codex.convtest",
        verified_email=EMAIL,
        password="BlinkTest1234",
    )
    user_id = str(account.user_id)
    repository = PostgresConversationRepository()
    conversation_id = "default"
    expected = "blink_chat_" + hashlib.sha256(
        f"{user_id}:{conversation_id}".encode("utf-8")
    ).hexdigest()[:48]

    first = repository.ensure(user_id=user_id, conversation_id=conversation_id)
    second = repository.ensure(user_id=user_id, conversation_id=conversation_id)
    assert first == expected == second

    with postgres_connection() as connection:
        conversation = connection.execute(
            "SELECT user_id::text, zep_session_id, client_conversation_id "
            "FROM conversations WHERE user_id = %s",
            (user_id,),
        ).fetchone()
        memory_link = connection.execute(
            "SELECT external_user_id FROM external_memory_links "
            "WHERE user_id = %s AND provider = 'zep'",
            (user_id,),
        ).fetchone()

    assert conversation["user_id"] == user_id
    assert conversation["zep_session_id"] == expected
    assert conversation["client_conversation_id"] == conversation_id
    assert memory_link["external_user_id"] == user_id

    repository.delete(user_id=user_id, conversation_id=conversation_id)
    with postgres_connection() as connection:
        remaining = connection.execute(
            "SELECT count(*) FROM conversations WHERE user_id = %s",
            (user_id,),
        ).fetchone()["count"]
    assert remaining == 0

    print("POSTGRES_CONVERSATION_OK")
    print("canonical_uuid=ok")
    print("stable_zep_thread_id=ok")
    print("mapping_delete=ok")
finally:
    cleanup()
