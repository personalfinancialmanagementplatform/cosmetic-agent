"""Verified-email member registration stored atomically in PostgreSQL."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from argon2 import PasswordHasher

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import (
    _normalize_email,
    _normalize_username,
    _validate_password,
)
from database.repositories.email_registration import (
    EmailRegistrationDispatch,
    EmailRegistrationError,
    EmailRegistrationRateLimitedError,
    InvalidEmailRegistrationCodeError,
)
from database.repositories.password_auth import (
    EmailUnavailableError,
    PasswordAccount,
    UsernameUnavailableError,
)


class PostgresEmailRegistrationRepository:
    def __init__(self, *, secret: str) -> None:
        if len((secret or "").strip()) < 24:
            raise EmailRegistrationError("Email 驗證服務尚未設定完成")
        self._secret = secret.encode("utf-8")
        self._hasher = PasswordHasher()

    def _hash(self, challenge_id: UUID, code: str) -> str:
        return hmac.new(
            self._secret,
            f"{challenge_id}:{code}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def issue(self, *, email: str) -> EmailRegistrationDispatch:
        normalized_email = _normalize_email(email)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=10)
        challenge_id = UUID(bytes=secrets.token_bytes(16), version=4)
        code = f"{secrets.randbelow(1_000_000):06d}"
        with postgres_connection() as connection:
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"registration:{normalized_email}",),
            )
            if connection.execute(
                "SELECT 1 FROM user_emails WHERE lower(email) = %s",
                (normalized_email,),
            ).fetchone():
                raise EmailUnavailableError("此 Email 已綁定會員")
            recent = connection.execute(
                "SELECT created_at FROM email_verification_challenges "
                "WHERE lower(email) = %s AND purpose = 'verify_email' "
                "ORDER BY created_at DESC LIMIT 1",
                (normalized_email,),
            ).fetchone()
            if recent and recent["created_at"] > now - timedelta(seconds=60):
                raise EmailRegistrationRateLimitedError("請稍候 60 秒再重新寄送")
            connection.execute(
                "UPDATE email_verification_challenges SET consumed_at = now() "
                "WHERE lower(email) = %s AND purpose = 'verify_email' "
                "AND consumed_at IS NULL",
                (normalized_email,),
            )
            connection.execute(
                """
                INSERT INTO email_verification_challenges (
                    id, email, code_hash, purpose, expires_at
                ) VALUES (%s, %s, %s, 'verify_email', %s)
                """,
                (
                    challenge_id,
                    normalized_email,
                    self._hash(challenge_id, code),
                    expires_at,
                ),
            )
        return EmailRegistrationDispatch(
            challenge_id=challenge_id,
            email=normalized_email,
            code=code,
            expires_in_seconds=600,
        )

    def invalidate(self, *, challenge_id: UUID) -> None:
        with postgres_connection() as connection:
            connection.execute(
                "UPDATE email_verification_challenges SET consumed_at = now() "
                "WHERE id = %s AND consumed_at IS NULL",
                (challenge_id,),
            )

    def consume_and_register(
        self,
        *,
        challenge_id: UUID,
        email: str,
        code: str,
        username: str,
        password: str,
    ) -> PasswordAccount:
        normalized_email = _normalize_email(email)
        normalized_username = _normalize_username(username)
        password_hash = self._hasher.hash(_validate_password(password))
        now = datetime.now(timezone.utc)
        failure: Exception | None = None
        account: PasswordAccount | None = None
        with postgres_connection() as connection:
            row = connection.execute(
                "SELECT * FROM email_verification_challenges "
                "WHERE id = %s FOR UPDATE",
                (challenge_id,),
            ).fetchone()
            if (
                row is None
                or row["purpose"] != "verify_email"
                or row["email"] != normalized_email
                or row["consumed_at"] is not None
                or row["expires_at"] <= now
                or row["attempt_count"] >= row["max_attempts"]
            ):
                failure = InvalidEmailRegistrationCodeError("驗證碼無效或已逾時")
            elif not hmac.compare_digest(
                row["code_hash"], self._hash(challenge_id, code)
            ):
                connection.execute(
                    "UPDATE email_verification_challenges "
                    "SET attempt_count = attempt_count + 1 WHERE id = %s",
                    (challenge_id,),
                )
                failure = InvalidEmailRegistrationCodeError("驗證碼不正確")
            elif connection.execute(
                "SELECT 1 FROM user_emails WHERE lower(email) = %s",
                (normalized_email,),
            ).fetchone():
                failure = EmailUnavailableError("此 Email 已綁定會員")
            elif connection.execute(
                "SELECT 1 FROM usernames WHERE lower(username) = %s",
                (normalized_username,),
            ).fetchone():
                failure = UsernameUnavailableError("此會員帳號已被使用")
            else:
                user_id = connection.execute(
                    "INSERT INTO users (status) VALUES ('active') RETURNING id"
                ).fetchone()["id"]
                connection.execute(
                    "INSERT INTO usernames (user_id, username) VALUES (%s, %s)",
                    (user_id, normalized_username),
                )
                connection.execute(
                    "INSERT INTO user_emails "
                    "(user_id, email, is_primary, verified_at) "
                    "VALUES (%s, %s, true, now())",
                    (user_id, normalized_email),
                )
                connection.execute(
                    "INSERT INTO password_credentials "
                    "(user_id, password_hash, hash_algorithm) "
                    "VALUES (%s, %s, 'argon2id')",
                    (user_id, password_hash),
                )
                connection.execute(
                    "UPDATE email_verification_challenges "
                    "SET consumed_at = now() WHERE id = %s",
                    (challenge_id,),
                )
                account = PasswordAccount(
                    user_id=user_id,
                    username=normalized_username,
                    account_status="active",
                    password_enabled=True,
                )
        if failure:
            raise failure
        if account is None:
            raise EmailRegistrationError("建立會員帳號失敗")
        return account
