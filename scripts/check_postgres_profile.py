"""Isolated PostgreSQL profile repository test."""

from __future__ import annotations

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from database.postgres.repositories.profile import (
    ProfileEmailMismatchError,
    PostgresProfileRepository,
)


EMAIL = "codex.profile@example.invalid"
USERNAME = "codex.profile_test"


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
        username=USERNAME,
        verified_email=EMAIL,
        password="BlinkTest1234",
    )
    repository = PostgresProfileRepository()
    saved = repository.save_profile(
        str(account.user_id),
        {
            "name": "Profile Test",
            "gender": "不透露",
            "birthday": "2000-01-02",
            "email": EMAIL,
            "skinType": "敏感肌",
            "allergens": ["酒精", "酒精", "香精"],
            "otherAllergen": "",
            "customerType": "理性型",
        },
    )
    assert saved["user_id"] == str(account.user_id)
    assert saved["email"] == EMAIL
    assert saved["allergens"] == ["酒精", "香精"]
    try:
        repository.save_profile(
            str(account.user_id),
            {**saved, "email": "other@example.invalid"},
        )
    except ProfileEmailMismatchError:
        pass
    else:
        raise AssertionError("unverified email change was accepted")
    print("POSTGRES_PROFILE_OK")
    print("canonical_uuid=ok")
    print("verified_email_only=ok")
    print("profile_roundtrip=ok")
finally:
    cleanup()
