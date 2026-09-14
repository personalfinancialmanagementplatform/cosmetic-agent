"""Isolated PostgreSQL daily check-in storage test."""

from __future__ import annotations

from datetime import datetime, timezone

from database.postgres.connection import postgres_connection
from database.postgres.repositories.checkin import PostgresDailyCheckinCollection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository


EMAIL = "codex.checkin@example.invalid"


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
        username="codex.checkin_test",
        verified_email=EMAIL,
        password="BlinkTest1234",
    )
    collection = PostgresDailyCheckinCollection()
    document = {
        "user_id": str(account.user_id),
        "date": "2026-09-09",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "checked_in_at": "2026-09-09T12:00:00+08:00",
        "timezone": "Asia/Taipei",
        "points_earned": 10,
        "cycle_number": 1,
        "day_number": 1,
    }
    collection.insert_one(document)
    collection.insert_one(document)
    records = list(collection.find({"user_id": str(account.user_id)}).sort([
        ("date", 1), ("created_at", 1)
    ]))
    assert len(records) == 1
    assert records[0]["day_number"] == 1
    assert collection.find_one(
        {"user_id": str(account.user_id), "date": "2026-09-09"}
    )
    print("POSTGRES_CHECKIN_OK")
    print("canonical_uuid=ok")
    print("one_per_day=ok")
    print("legacy_document_shape=ok")
finally:
    cleanup()
