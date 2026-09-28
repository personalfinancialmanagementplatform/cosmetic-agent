"""PostgreSQL implementation of member username/password authentication."""

from __future__ import annotations

import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

try:
    from psycopg.errors import UniqueViolation
except ModuleNotFoundError:
    class UniqueViolation(Exception):
        """Fallback used only without the optional PostgreSQL driver."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from database.postgres.connection import postgres_connection
from database.repositories.password_auth import (
    AccountLockedError,
    EmailUnavailableError,
    InvalidCredentialsError,
    PasswordAccount,
    PasswordAlreadySetError,
    PasswordAuthError,
    PasswordAuthValidationError,
    PasswordNotSetError,
    UsernameUnavailableError,
)

ConnectionContextFactory = Callable[
    [], AbstractContextManager[Any]
]

_USERNAME_PATTERN = re.compile(r"^[a-z0-9._]{4,20}$")
_EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
_RESERVED_USERNAMES = {
    "admin",
    "administrator",
    "blink",
    "blinkai",
    "help",
    "moderator",
    "official",
    "root",
    "support",
    "system",
}
_MAX_FAILED_ATTEMPTS = 5
_LOCK_MINUTES = 10


def _normalize_username(value: str) -> str:
    username = (value or "").strip().lower().removeprefix("@")
    if not _USERNAME_PATTERN.fullmatch(username):
        raise PasswordAuthValidationError(
            "會員帳號須為 4–20 個字元，只能使用小寫英文字母、數字、句點與底線"
        )
    if username.startswith(".") or username.endswith(".") or ".." in username:
        raise PasswordAuthValidationError("會員帳號的句點位置不正確")
    if username in _RESERVED_USERNAMES:
        raise PasswordAuthValidationError("這個會員帳號為系統保留名稱")
    return username


def _normalize_email(value: str) -> str:
    email = (value or "").strip().lower()
    if len(email) > 254 or not _EMAIL_PATTERN.fullmatch(email):
        raise PasswordAuthValidationError("Email 格式不正確")
    return email


def _validate_password(value: str) -> str:
    password = value or ""
    if len(password) < 8 or len(password) > 72:
        raise PasswordAuthValidationError("會員密碼須為 8–72 個字元")
    if not any(character.isalpha() for character in password):
        raise PasswordAuthValidationError("會員密碼至少需要一個英文字母")
    if not any(character.isdigit() for character in password):
        raise PasswordAuthValidationError("會員密碼至少需要一個數字")
    return password


class PostgresPasswordAuthRepository:
    """Store password state only as Argon2id hashes in PostgreSQL."""

    def __init__(
        self,
        connection_factory: ConnectionContextFactory = postgres_connection,
        password_hasher: PasswordHasher | None = None,
    ) -> None:
        self._connection_factory = connection_factory
        self._hasher = password_hasher or PasswordHasher()
        self._dummy_hash = self._hasher.hash("blink-dummy-password-7391")

    @staticmethod
    def _lock(connection: Any, key: str) -> None:
        connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (key,),
        )

    @staticmethod
    def _account(row: dict[str, Any], *, password_enabled: bool) -> PasswordAccount:
        return PasswordAccount(
            user_id=row["user_id"],
            username=row["username"],
            account_status=row["status"],
            password_enabled=password_enabled,
        )

    def register(
        self,
        *,
        username: str,
        verified_email: str,
        password: str,
    ) -> PasswordAccount:
        normalized_username = _normalize_username(username)
        normalized_email = _normalize_email(verified_email)
        password_hash = self._hasher.hash(_validate_password(password))

        try:
            with self._connection_factory() as connection:
                for key in sorted(
                    (f"email:{normalized_email}", f"username:{normalized_username}")
                ):
                    self._lock(connection, key)
                if connection.execute(
                    "SELECT 1 FROM usernames WHERE lower(username) = %s",
                    (normalized_username,),
                ).fetchone():
                    raise UsernameUnavailableError("此會員帳號已被使用")
                if connection.execute(
                    "SELECT 1 FROM user_emails WHERE lower(email) = %s",
                    (normalized_email,),
                ).fetchone():
                    raise EmailUnavailableError("此 Email 已綁定其他會員")

                user_id = connection.execute(
                    "INSERT INTO users (status) VALUES ('active') RETURNING id",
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
            return PasswordAccount(
                user_id=user_id,
                username=normalized_username,
                account_status="active",
                password_enabled=True,
            )
        except UniqueViolation as error:
            constraint = error.diag.constraint_name or ""
            if "username" in constraint:
                raise UsernameUnavailableError("此會員帳號已被使用") from error
            if "email" in constraint:
                raise EmailUnavailableError("此 Email 已綁定其他會員") from error
            raise

    def authenticate(self, *, username: str, password: str) -> PasswordAccount:
        try:
            normalized_username = _normalize_username(username)
        except PasswordAuthValidationError:
            normalized_username = ""

        failure: PasswordAuthError | None = None
        account: PasswordAccount | None = None
        with self._connection_factory() as connection:
            self._lock(connection, f"password-login:{normalized_username}")
            row = connection.execute(
                """
                SELECT u.id AS user_id, u.status, un.username
                FROM usernames AS un
                JOIN users AS u ON u.id = un.user_id
                WHERE lower(un.username) = %s AND u.deleted_at IS NULL
                FOR UPDATE OF u, un
                """,
                (normalized_username,),
            ).fetchone()
            if row is not None:
                credential = connection.execute(
                    "SELECT password_hash, failed_attempts, locked_until "
                    "FROM password_credentials WHERE user_id = %s FOR UPDATE",
                    (row["user_id"],),
                ).fetchone()
                row.update(
                    credential
                    or {
                        "password_hash": None,
                        "failed_attempts": 0,
                        "locked_until": None,
                    }
                )

            if row is None:
                try:
                    self._hasher.verify(self._dummy_hash, password or "")
                except (InvalidHashError, VerifyMismatchError):
                    pass
                failure = InvalidCredentialsError("會員帳號或密碼不正確")
            elif row["status"] != "active":
                failure = InvalidCredentialsError("會員帳號或密碼不正確")
            elif row["password_hash"] is None:
                failure = PasswordNotSetError("此帳號尚未設定會員密碼")
            elif row["locked_until"] and row["locked_until"] > datetime.now(timezone.utc):
                failure = AccountLockedError("登入嘗試過多，請稍後再試")
            else:
                try:
                    password_valid = self._hasher.verify(
                        row["password_hash"], password or ""
                    )
                except (InvalidHashError, VerifyMismatchError):
                    password_valid = False
                if not password_valid:
                    attempts = int(row["failed_attempts"] or 0) + 1
                    locked_until = (
                        datetime.now(timezone.utc) + timedelta(minutes=_LOCK_MINUTES)
                        if attempts >= _MAX_FAILED_ATTEMPTS
                        else None
                    )
                    connection.execute(
                        "UPDATE password_credentials "
                        "SET failed_attempts = %s, locked_until = %s "
                        "WHERE user_id = %s",
                        (attempts, locked_until, row["user_id"]),
                    )
                    failure = InvalidCredentialsError("會員帳號或密碼不正確")
                else:
                    replacement_hash = None
                    if self._hasher.check_needs_rehash(row["password_hash"]):
                        replacement_hash = self._hasher.hash(password)
                    connection.execute(
                        "UPDATE password_credentials "
                        "SET failed_attempts = 0, locked_until = NULL, "
                        "password_hash = COALESCE(%s, password_hash) "
                        "WHERE user_id = %s",
                        (replacement_hash, row["user_id"]),
                    )
                    account = self._account(row, password_enabled=True)

        if failure:
            raise failure
        if account is None:
            raise InvalidCredentialsError("會員帳號或密碼不正確")
        return account

    def set_initial_password(self, *, user_id: UUID, new_password: str) -> None:
        password_hash = self._hasher.hash(_validate_password(new_password))
        with self._connection_factory() as connection:
            self._lock(connection, f"password-user:{user_id}")
            if not connection.execute(
                "SELECT 1 FROM users WHERE id = %s AND deleted_at IS NULL FOR UPDATE",
                (user_id,),
            ).fetchone():
                raise InvalidCredentialsError("找不到會員帳號")
            if connection.execute(
                "SELECT 1 FROM password_credentials WHERE user_id = %s FOR UPDATE",
                (user_id,),
            ).fetchone():
                raise PasswordAlreadySetError("此帳號已設定會員密碼")
            connection.execute(
                "INSERT INTO password_credentials "
                "(user_id, password_hash, hash_algorithm) "
                "VALUES (%s, %s, 'argon2id')",
                (user_id, password_hash),
            )

    def change_password(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
    ) -> None:
        _validate_password(new_password)
        failure: PasswordAuthError | None = None
        with self._connection_factory() as connection:
            self._lock(connection, f"password-user:{user_id}")
            row = connection.execute(
                "SELECT password_hash, failed_attempts, locked_until "
                "FROM password_credentials WHERE user_id = %s FOR UPDATE",
                (user_id,),
            ).fetchone()
            if row is None:
                failure = PasswordNotSetError("此帳號尚未設定會員密碼")
            elif row["locked_until"] and row["locked_until"] > datetime.now(timezone.utc):
                failure = AccountLockedError("密碼驗證嘗試過多，請稍後再試")
            else:
                try:
                    password_valid = self._hasher.verify(
                        row["password_hash"], current_password or ""
                    )
                except (InvalidHashError, VerifyMismatchError):
                    password_valid = False
                if not password_valid:
                    attempts = int(row["failed_attempts"] or 0) + 1
                    locked_until = (
                        datetime.now(timezone.utc) + timedelta(minutes=_LOCK_MINUTES)
                        if attempts >= _MAX_FAILED_ATTEMPTS
                        else None
                    )
                    connection.execute(
                        "UPDATE password_credentials "
                        "SET failed_attempts = %s, locked_until = %s "
                        "WHERE user_id = %s",
                        (attempts, locked_until, user_id),
                    )
                    failure = InvalidCredentialsError("原密碼不正確")
                else:
                    password_hash = self._hasher.hash(new_password)
                    connection.execute(
                        "UPDATE password_credentials SET password_hash = %s, "
                        "hash_algorithm = 'argon2id', password_changed_at = now(), "
                        "failed_attempts = 0, locked_until = NULL WHERE user_id = %s",
                        (password_hash, user_id),
                    )

        if failure:
            raise failure
