"""Email delivery boundary for verified-email registration."""

from __future__ import annotations

import os
from uuid import UUID

from database.postgres.repositories.email_registration import (
    PostgresEmailRegistrationRepository,
)
from database.repositories.password_auth import PasswordAccount
from tools.auth.password_reset_mailer import SmtpPasswordResetMailer


class PostgresEmailRegistrationService:
    def __init__(self) -> None:
        self._repository = PostgresEmailRegistrationRepository(
            secret=os.getenv("PASSWORD_RESET_SECRET", "")
        )
        self._mailer = SmtpPasswordResetMailer(
            subject="BLINK AI 註冊驗證碼",
            introduction="你的 BLINK AI 註冊驗證碼是：",
        )

    def request_code(self, *, email: str):
        dispatch = self._repository.issue(email=email)
        try:
            self._mailer.send_code(
                recipient=dispatch.email,
                code=dispatch.code,
                expires_in_minutes=dispatch.expires_in_seconds // 60,
            )
        except Exception:
            self._repository.invalidate(challenge_id=dispatch.challenge_id)
            raise
        return dispatch

    def confirm(
        self,
        *,
        request_id: UUID,
        email: str,
        code: str,
        username: str,
        password: str,
    ) -> PasswordAccount:
        return self._repository.consume_and_register(
            challenge_id=request_id,
            email=email,
            code=code,
            username=username,
            password=password,
        )


def create_postgres_email_registration_service() -> PostgresEmailRegistrationService:
    return PostgresEmailRegistrationService()
