"""No-network integration check for the public PostgreSQL recovery service."""

from __future__ import annotations

import os
from uuid import uuid4

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from database.postgres.repositories.password_reset import PostgresPasswordResetRepository
from database.repositories.password_reset import InvalidPasswordResetCodeError
from tools.auth.password_reset_mailer import RecordingPasswordResetMailer
from tools.auth.postgres_password_recovery import PostgresPasswordRecoveryService


def main() -> None:
    marker = uuid4().hex[:12]
    email = f"recovery_{marker}@example.test"
    username = f"r{marker}"[:20]
    auth = PostgresPasswordAuthRepository()
    account = auth.register(
        username=username,
        verified_email=email,
        password="BlinkOld1234",
    )
    mailer = RecordingPasswordResetMailer()
    repository = PostgresPasswordResetRepository(
        secret="integration-test-only-secret-32-characters-minimum",
        code_factory=lambda: "123456",
    )
    service = PostgresPasswordRecoveryService(repository=repository, mailer=mailer)

    try:
        unknown = service.request_code(email=f"unknown_{marker}@example.test")
        assert unknown.expires_in_seconds == 600
        assert not mailer.messages

        issued = service.request_code(email=email)
        assert mailer.messages[0].code == "123456"
        try:
            service.confirm_code(
                request_id=issued.request_id,
                code="000000",
                new_password="BlinkNew1234",
            )
        except InvalidPasswordResetCodeError:
            pass
        else:
            raise AssertionError("wrong code accepted")

        recovered_user_id = service.confirm_code(
            request_id=issued.request_id,
            code="123456",
            new_password="BlinkNew1234",
        )
        assert recovered_user_id == account.user_id
        assert auth.authenticate(username=username, password="BlinkNew1234").user_id == account.user_id
        print(
            "unknown_email_generic=true mail_sent_once=true fixed_code=true "
            "wrong_code_rejected=true new_password_login=true"
        )
    finally:
        with postgres_connection() as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (account.user_id,))


if __name__ == "__main__":
    if not os.getenv("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is required")
    main()
