"""PostgreSQL storage for member quiz attempts and answers."""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID, uuid4, uuid5

from core.quiz_submission import QuizSubmissionConflict

from database.postgres.connection import postgres_jsonb

from database.postgres.connection import postgres_connection
from database.postgres.repositories.profile import postgres_profile_repository


class PostgresQuizRepository:
    def record(
        self,
        *,
        user_id: str,
        quiz_version: str,
        selected_answers: dict[str, str],
        quiz_result: dict[str, Any],
        session_id: str | None = None,
        message_id: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        canonical_user_id = UUID(str(user_id))
        event_id = uuid4()
        result_data = {
            **quiz_result,
            "event_id": str(event_id),
            "session_id": session_id,
            "message_id": message_id,
        }
        attempt_id = uuid4()
        if request_id:
            request_id = str(UUID(request_id))
            attempt_id = uuid5(canonical_user_id, "customer-quiz:" + request_id)
            fingerprint = hashlib.sha256(json.dumps({
                "version": quiz_version, "answers": selected_answers,
                "session_id": session_id, "message_id": message_id,
            }, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            result_data["_submission"] = {"request_id": request_id, "fingerprint": fingerprint}
        with postgres_connection() as connection:
            inserted = connection.execute(
                """
                INSERT INTO quiz_attempts (
                    id, user_id, quiz_key, quiz_version, status,
                    result_data, completed_at
                ) VALUES (%s, %s, 'customer_type', %s, 'completed', %s, now())
                ON CONFLICT (id) DO NOTHING
                RETURNING id
                """,
                (attempt_id, canonical_user_id, quiz_version, postgres_jsonb(result_data)),
            ).fetchone()
            if inserted is None:
                # Existing PK serializes concurrent inserts. The next READ COMMITTED
                # statement observes the winner, including its atomic answers/event.
                existing = connection.execute(
                    "SELECT result_data FROM quiz_attempts WHERE id = %s AND user_id = %s "
                    "AND quiz_key = 'customer_type' AND status = 'completed'",
                    (attempt_id, canonical_user_id),
                ).fetchone()
                saved = (existing or {}).get("result_data") or {}
                if not request_id or saved.get("_submission") != result_data.get("_submission"):
                    raise QuizSubmissionConflict()
                return {
                    **{key: value for key, value in saved.items()
                       if key not in {"_submission", "session_id", "message_id"}},
                    "ok": True, "replayed": True,
                    "profile_synced": True,
                    "event_mongo_id": None, "quiz_result_mongo_id": None,
                    "quiz_result_id": str(attempt_id), "quiz_version": quiz_version,
                    "request_id": request_id,
                }
            for question_key, answer in selected_answers.items():
                connection.execute(
                    "INSERT INTO quiz_answers "
                    "(attempt_id, question_key, answer_data) VALUES (%s, %s, %s)",
                    (attempt_id, question_key, postgres_jsonb({"answer_id": answer})),
                )
            connection.execute(
                "INSERT INTO audit_events "
                "(id, actor_user_id, event_type, target_type, target_id) "
                "VALUES (%s, %s, 'quiz_completed', 'quiz_attempt', %s)",
                (event_id, canonical_user_id, str(attempt_id)),
            )
            primary_type = str(quiz_result.get("primary_type") or "").strip()
            if primary_type:
                postgres_profile_repository.update_customer_type(
                    user_id=str(canonical_user_id), customer_type=primary_type,
                    connection=connection,
                )
        return {
            "ok": True,
            "event_id": str(event_id),
            "event_mongo_id": None,
            "quiz_result_id": str(attempt_id),
            "quiz_result_mongo_id": None,
            "quiz_version": quiz_version,
            **quiz_result,
            "request_id": request_id,
            "replayed": False,
            "profile_synced": True,
        }

    def latest(self, *, user_id: str) -> dict[str, Any]:
        canonical_user_id = UUID(str(user_id))
        with postgres_connection() as connection:
            row = connection.execute(
                """
                SELECT id, quiz_version, result_data, completed_at
                FROM quiz_attempts
                WHERE user_id = %s AND quiz_key = 'customer_type'
                  AND status = 'completed'
                ORDER BY completed_at DESC NULLS LAST, started_at DESC
                LIMIT 1
                """,
                (canonical_user_id,),
            ).fetchone()
        if row is None:
            return {"ok": True, "has_completed": False, "result": None}
        result_data = row["result_data"] or {}
        return {
            "ok": True,
            "has_completed": True,
            "result": {
                "quiz_result_id": str(row["id"]),
                "quiz_version": row["quiz_version"],
                "primary_type": result_data.get("primary_type"),
                "secondary_type": result_data.get("secondary_type"),
                "scores": result_data.get("scores", {}),
                "confidence": result_data.get("confidence", 0),
                "completed_at": (
                    row["completed_at"].isoformat() if row["completed_at"] else None
                ),
            },
        }


postgres_quiz_repository = PostgresQuizRepository()
