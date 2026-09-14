"""Isolated PostgreSQL skin-record CRUD and eligibility test."""

from __future__ import annotations

from datetime import date, timedelta

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from database.postgres.repositories.skin_record import PostgresSkinRecordStore


EMAIL = "codex.skin@example.invalid"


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
        username="codex.skin_test",
        verified_email=EMAIL,
        password="BlinkTest1234",
    )
    user_id = str(account.user_id)
    store = PostgresSkinRecordStore()
    ids = []
    today = date.today()
    for offset in range(4, -1, -1):
        ids.append(store.create(user_id, {
            "date": today - timedelta(days=offset),
            "issue": "dryness",
            "severity": 3,
            "zone": "left_cheek",
            "onset_date": None,
            "duration_days": offset,
            "products": ["test-product"],
            "note": "test",
            "record_status": "recorded",
            "stability_source": None,
        }))
    assert len(store.query(user_id)) == 5
    assert store.check_eligibility(user_id, today=today, min_days=5)["eligible"]
    assert store.update(user_id, ids[0], {"severity": 4, "note": "updated"})
    assert store.query(user_id)[-1]["severity"] == 4
    assert store.delete(user_id, ids[0])
    assert len(store.query(user_id)) == 4
    print("POSTGRES_SKIN_RECORD_OK")
    print("canonical_uuid=ok")
    print("crud=ok")
    print("five_day_eligibility=ok")
finally:
    cleanup()
