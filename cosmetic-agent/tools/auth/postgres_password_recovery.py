"""PostgreSQL-backed public password recovery service."""

from __future__ import annotations

import os
from dataclasses import dataclass
from uuid import UUID, uuid4

from database.postgres.repositories.password_reset import PostgresPasswordResetRepository
from database.repositories.password_reset import (
    InvalidPasswordResetCodeError,
    PasswordResetDispatch,
    PasswordResetError,
    PasswordResetUnavailableError,
)
from tools.auth.password_reset_mailer import (
    PasswordResetMailError,
    PasswordResetMailer,
    SmtpPasswordResetMailer,
)


@dataclass(frozen=True, slots=True)
class PasswordRecoveryRequest:
    request_id: UUID
    expires_in_seconds: int


class PasswordRecoveryDeliveryError(PasswordResetError):
    """Raised after a newly-created challenge is invalidated on mail failure."""


class PasswordRecoveryNotConfiguredError(PasswordResetError):
    """The shared mail or code-signing configuration is unavailable."""


class PostgresPasswordRecoveryService:
    def __init__(
        self,
        *,
        repository: PostgresPasswordResetRepository,
        mailer: PasswordResetMailer,
    ) -> None:
        self._repository = repository
        self._mailer = mailer

    def request_code(self, *, email: str) -> PasswordRecoveryRequest:
        try:
            dispatch = self._repository.issue(email=email)
        except PasswordResetUnavailableError:
            # Keep the public response shape identical for unknown addresses.
            return PasswordRecoveryRequest(request_id=uuid4(), expires_in_seconds=600)

        self._deliver(dispatch)
        return PasswordRecoveryRequest(
            request_id=dispatch.challenge_id,
            expires_in_seconds=dispatch.expires_in_seconds,
        )

    def request_member_code(self, *, user_id: str) -> dict[str, str]:
        dispatch = self._repository.issue(user_id=UUID(user_id))
        self._deliver(dispatch)
        local, domain = dispatch.email.rsplit("@", 1)
        return {
            "challenge_id": str(dispatch.challenge_id),
            "masked_email": f"{local[:1]}***@{domain}",
        }

    def _deliver(self, dispatch: PasswordResetDispatch) -> None:
        try:
            self._mailer.send_code(
                recipient=dispatch.email,
                code=dispatch.code,
                expires_in_minutes=dispatch.expires_in_seconds // 60,
            )
        except Exception as error:
            self._repository.invalidate(challenge_id=dispatch.challenge_id)
            raise PasswordRecoveryDeliveryError("驗證信寄送失敗") from error

    def confirm_code(
        self,
        *,
        request_id: UUID,
        code: str,
        new_password: str,
    ) -> UUID:
        return self._repository.consume(
            challenge_id=request_id,
            code=code,
            new_password=new_password,
        )

    def confirm_member_code(
        self, *, user_id: str, challenge_id: str, code: str, new_password: str
    ) -> UUID:
        try:
            request_id, owner_id = UUID(challenge_id), UUID(user_id)
        except (ValueError, TypeError, AttributeError) as error:
            raise InvalidPasswordResetCodeError("驗證碼已失效，請重新取得") from error
        return self._repository.consume(
            challenge_id=request_id, code=code, new_password=new_password,
            expected_user_id=owner_id,
        )


def create_postgres_password_recovery_service() -> PostgresPasswordRecoveryService:
    secret = os.getenv("PASSWORD_RESET_SECRET", "")
    try:
        return PostgresPasswordRecoveryService(
            repository=PostgresPasswordResetRepository(secret=secret),
            mailer=SmtpPasswordResetMailer(),
        )
    except (ValueError, PasswordResetMailError) as error:
        raise PasswordRecoveryNotConfiguredError("寄信服務尚未設定完成") from error
