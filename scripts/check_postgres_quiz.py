"""Isolated PostgreSQL quiz storage test."""

from __future__ import annotations

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from database.postgres.repositories.quiz import PostgresQuizRepository


EMAIL = "codex.quiz@example.invalid"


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
        username="codex.quiz_test",
        verified_email=EMAIL,
        password="BlinkTest1234",
    )
    repository = PostgresQuizRepository()
    recorded = repository.record(
        user_id=str(account.user_id),
        quiz_version="v2",
        selected_answers={"q1": "a1", "q2": "a2", "q3": "a3"},
        quiz_result={
            "primary_type": "ingredient_researcher",
            "secondary_type": "function_oriented",
            "scores": {"ingredient_researcher": 0.8},
            "confidence": 0.7,
        },
    )
    latest = repository.latest(user_id=str(account.user_id))
    assert recorded["quiz_result_id"] == latest["result"]["quiz_result_id"]
    assert latest["result"]["primary_type"] == "ingredient_researcher"
    with postgres_connection() as connection:
        answer_count = connection.execute(
            "SELECT count(*) AS value FROM quiz_answers WHERE attempt_id = %s",
            (recorded["quiz_result_id"],),
        ).fetchone()["value"]
    assert answer_count == 3
    print("POSTGRES_QUIZ_OK")
    print("canonical_uuid=ok")
    print("answers=3")
    print("latest_result=ok")
finally:
    cleanup()
