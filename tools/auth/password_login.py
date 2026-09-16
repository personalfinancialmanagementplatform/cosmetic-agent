from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from neo4j.exceptions import Neo4jError


USERNAME_PATTERN = re.compile(r"^[a-z0-9._]{4,20}$")
RESERVED_USERNAMES = frozenset(
    {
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
)

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_KEY_LENGTH = 32


class PasswordAuthError(Exception):
    """Base exception for password authentication."""


class UsernameValidationError(PasswordAuthError):
    pass


class PasswordValidationError(PasswordAuthError):
    pass


class PasswordAlreadySetError(PasswordAuthError):
    pass


class PasswordNotSetError(PasswordAuthError):
    pass


class UsernameAlreadyExistsError(PasswordAuthError):
    pass


class AccountNotFoundError(PasswordAuthError):
    pass


class UsernameAlreadySetError(PasswordAuthError):
    pass


class UsernameChangeCooldownError(PasswordAuthError):
    def __init__(self, available_at: datetime):
        self.available_at = available_at
        super().__init__(
            "會員帳號每 7 天只能修改一次，"
            f"請於 {available_at.date().isoformat()} 後再試"
        )


class InvalidCredentialsError(PasswordAuthError):
    pass


class LoginRateLimitedError(PasswordAuthError):
    pass


class OAuthIdentityAlreadyLinkedError(PasswordAuthError):
    pass


class LastLoginMethodError(PasswordAuthError):
    pass


class EmailIdentityConflictError(PasswordAuthError):
    pass


def normalize_username(value: str) -> str:
    normalized = (value or "").strip().lower()
    if normalized.startswith("@"):
        normalized = normalized[1:]
    return normalized


def normalize_email(value: str) -> str:
    return (value or "").strip().lower()


def validate_username(value: str) -> str:
    normalized = normalize_username(value)
    if not USERNAME_PATTERN.fullmatch(normalized):
        raise UsernameValidationError(
            "會員帳號須為 4–20 個字元，只能使用小寫英文字母、數字、句點與底線"
        )
    if normalized.startswith(".") or normalized.endswith("."):
        raise UsernameValidationError("會員帳號不能以句點開頭或結尾")
    if ".." in normalized:
        raise UsernameValidationError("會員帳號不能包含連續句點")
    if normalized in RESERVED_USERNAMES:
        raise UsernameValidationError("這個會員帳號為系統保留名稱，請換一個")
    return normalized


USERNAME_CHANGE_COOLDOWN = timedelta(days=7)


def ensure_username_change_allowed(
    last_changed_at: datetime | None,
    *,
    now: datetime | None = None,
) -> datetime | None:
    """Return the next allowed time or raise when the seven-day window is active."""
    if last_changed_at is None:
        return None

    current_time = now or datetime.now(timezone.utc)
    if last_changed_at.tzinfo is None:
        last_changed_at = last_changed_at.replace(tzinfo=timezone.utc)
    available_at = last_changed_at + USERNAME_CHANGE_COOLDOWN
    if current_time < available_at:
        raise UsernameChangeCooldownError(available_at)
    return available_at


def ensure_oauth_unlink_allowed(
    *,
    providers: list[str] | tuple[str, ...],
    has_password: bool,
    provider: str,
) -> None:
    """Prevent a member from removing their final usable login method."""
    normalized_provider = (provider or "").strip().lower()
    if normalized_provider not in {"google", "line"}:
        raise PasswordAuthError("不支援的快速登入來源")

    linked_providers = {
        item.strip().lower()
        for item in providers
        if item and item.strip().lower() in {"google", "line"}
    }
    if normalized_provider not in linked_providers:
        return
    if not has_password and len(linked_providers) <= 1:
        raise LastLoginMethodError(
            "這是目前唯一的登入方式，請先設定密碼或綁定另一個平台"
        )


def build_default_username_base(*, email: str = "", display_name: str = "") -> str:
    """Build a safe username base without assuming the OAuth provider returns email."""
    source = (email or "").split("@", 1)[0] or (display_name or "")
    normalized = re.sub(r"[^a-z0-9._]+", ".", source.strip().lower())
    normalized = re.sub(r"\.{2,}", ".", normalized).strip(".")
    if not normalized:
        return "blink"
    if len(normalized) < 4 or normalized in RESERVED_USERNAMES:
        normalized = f"blink.{normalized}"
    normalized = normalized[:20].rstrip(".")
    try:
        return validate_username(normalized)
    except UsernameValidationError:
        return "blink"


def validate_password(password: str) -> None:
    if len(password or "") < 8:
        raise PasswordValidationError("會員密碼至少需要 8 個字元")
    if len(password) > 72:
        raise PasswordValidationError("會員密碼不可超過 72 個字元")
    if not any(character.isalpha() for character in password):
        raise PasswordValidationError("會員密碼至少需要一個英文字母")
    if not any(character.isdigit() for character in password):
        raise PasswordValidationError("會員密碼至少需要一個數字")


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_password(password: str) -> str:
    validate_password(password)
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_KEY_LENGTH,
    )
    return "$".join(
        (
            "scrypt",
            str(SCRYPT_N),
            str(SCRYPT_R),
            str(SCRYPT_P),
            _b64encode(salt),
            _b64encode(digest),
        )
    )


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, n_value, r_value, p_value, salt_value, digest_value = (
            encoded_hash.split("$", 5)
        )
        if algorithm != "scrypt":
            return False
        expected = _b64decode(digest_value)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=_b64decode(salt_value),
            n=int(n_value),
            r=int(r_value),
            p=int(p_value),
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)
    except (TypeError, ValueError):
        return False


class LoginAttemptLimiter:
    def __init__(self, *, max_attempts: int = 5, window_seconds: int = 600):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def ensure_allowed(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = [
                attempted_at
                for attempted_at in self._attempts.get(key, [])
                if now - attempted_at < self.window_seconds
            ]
            self._attempts[key] = recent
            if len(recent) >= self.max_attempts:
                raise LoginRateLimitedError("登入嘗試過多，請 10 分鐘後再試")

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._attempts.setdefault(key, []).append(time.monotonic())

    def clear(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)


class PasswordAuthService:
    def __init__(self, driver: Any):
        self.driver = driver
        self._constraints_ready = False
        self._constraints_lock = threading.Lock()
        self._limiter = LoginAttemptLimiter()
        self._dummy_hash = hash_password("dummy-password-123")

    def _ensure_constraints(self) -> None:
        if self._constraints_ready:
            return
        with self._constraints_lock:
            if self._constraints_ready:
                return
            queries = (
                """
                CREATE CONSTRAINT password_identity_username_unique IF NOT EXISTS
                FOR (identity:PasswordIdentity)
                REQUIRE identity.username_normalized IS UNIQUE
                """,
                """
                MATCH (user:User)-[:HAS_PASSWORD_IDENTITY]->(identity:PasswordIdentity)
                WHERE user.username_normalized IS NULL
                SET user.username = identity.username,
                    user.username_normalized = identity.username_normalized
                """,
                """
                CREATE CONSTRAINT user_username_unique IF NOT EXISTS
                FOR (user:User)
                REQUIRE user.username_normalized IS UNIQUE
                """,
                """
                CREATE CONSTRAINT oauth_identity_key_unique IF NOT EXISTS
                FOR (identity:OAuthIdentity)
                REQUIRE identity.identity_key IS UNIQUE
                """,
                """
                MATCH (user:User)
                WHERE user.email_normalized IS NULL
                  AND user.oauth_email IS NOT NULL
                  AND trim(user.oauth_email) <> ''
                SET user.email_normalized = toLower(trim(user.oauth_email)),
                    user.email_verified = true
                """,
                """
                CREATE CONSTRAINT user_verified_email_unique IF NOT EXISTS
                FOR (user:User)
                REQUIRE user.email_normalized IS UNIQUE
                """,
            )
            with self.driver.session() as session:
                for query in queries:
                    session.run(query).consume()
            self._constraints_ready = True

    def is_username_available(self, username: str) -> bool:
        normalized = validate_username(username)
        self._ensure_constraints()
        query = """
        MATCH (user:User {username_normalized: $username})
        RETURN count(user) = 0 AS available
        """
        with self.driver.session() as session:
            record = session.run(query, username=normalized).single()
        return bool(record and record["available"])

    def register(self, *, username: str, password: str) -> dict[str, str]:
        normalized = validate_username(username)
        validate_password(password)
        self._ensure_constraints()

        now = datetime.now(timezone.utc).isoformat()
        user_id = f"user-{uuid.uuid4().hex}"
        encoded_password = hash_password(password)
        query = """
        CREATE (user:User {
            user_id: $user_id,
            username: $username,
            username_normalized: $username,
            created_at: datetime($now),
            updated_at: datetime($now)
        })
        CREATE (identity:PasswordIdentity {
            username: $username,
            username_normalized: $username,
            password_hash: $password_hash,
            created_at: datetime($now),
            updated_at: datetime($now)
        })
        CREATE (user)-[:HAS_PASSWORD_IDENTITY]->(identity)
        RETURN user.user_id AS user_id, user.username AS username
        """
        try:
            with self.driver.session() as session:
                record = session.run(
                    query,
                    user_id=user_id,
                    username=normalized,
                    password_hash=encoded_password,
                    now=now,
                ).single()
        except Neo4jError as error:
            error_code = getattr(error, "code", "") or ""
            if "ConstraintValidationFailed" in error_code:
                raise UsernameAlreadyExistsError("這個會員帳號已被使用") from error
            raise

        if record is None:
            raise PasswordAuthError("建立會員帳號失敗")
        return {"user_id": record["user_id"], "username": record["username"]}

    def _assign_generated_username(
        self,
        *,
        user_id: str,
        email: str = "",
        display_name: str = "",
    ) -> str:
        base = build_default_username_base(email=email, display_name=display_name)
        candidates = [] if base == "blink" else [base]
        for _ in range(20):
            suffix = f"{secrets.randbelow(10_000):04d}"
            prefix = base[:15].rstrip(".") or "blink"
            candidates.append(f"{prefix}_{suffix}")

        query = """
        MATCH (user:User {user_id: $user_id})
        WHERE user.username_normalized IS NULL
        SET user.username = $username,
            user.username_normalized = $username,
            user.updated_at = datetime($now)
        RETURN user.username AS username
        """
        now = datetime.now(timezone.utc).isoformat()
        for candidate in candidates:
            try:
                with self.driver.session() as session:
                    record = session.run(
                        query,
                        user_id=user_id,
                        username=candidate,
                        now=now,
                    ).single()
            except Neo4jError as error:
                error_code = getattr(error, "code", "") or ""
                if "ConstraintValidationFailed" in error_code:
                    continue
                raise
            if record is not None:
                return record["username"]

            account = self.get_user_account(user_id)
            if account and account["username"]:
                return account["username"]
            raise AccountNotFoundError("找不到快速登入會員資料，請重新登入")

        raise PasswordAuthError("暫時無法產生唯一會員帳號，請稍後再試")

    def ensure_oauth_user(
        self,
        *,
        user_id: str,
        provider: str,
        provider_subject: str,
        display_name: str = "",
        email: str = "",
        email_verified: bool = False,
    ) -> dict[str, str | None]:
        if provider not in {"google", "line"}:
            raise PasswordAuthError("不支援的快速登入來源")
        if not user_id or not provider_subject:
            raise PasswordAuthError("快速登入資料不完整")

        self._ensure_constraints()
        now = datetime.now(timezone.utc).isoformat()
        normalized_email = normalize_email(email) if email_verified else ""
        identity_key = f"{provider}:{provider_subject}"
        with self.driver.session() as session:
            existing_identity = session.run(
                """
                MATCH (user:User)-[:HAS_OAUTH_IDENTITY]->(
                    identity:OAuthIdentity {identity_key: $identity_key}
                )
                RETURN user.user_id AS user_id
                """,
                identity_key=identity_key,
            ).single()
            email_user = None
            if normalized_email:
                email_user = session.run(
                    """
                    MATCH (user:User {email_normalized: $email})
                    RETURN user.user_id AS user_id
                    """,
                    email=normalized_email,
                ).single()

            resolved_user_id = (
                existing_identity["user_id"]
                if existing_identity is not None
                else email_user["user_id"]
                if email_user is not None
                else user_id
            )
            if (
                existing_identity is not None
                and email_user is not None
                and existing_identity["user_id"] != email_user["user_id"]
            ):
                raise EmailIdentityConflictError(
                    "此 Email 與快速登入資料分屬不同會員，請聯絡客服協助合併"
                )

            record = session.run(
                """
                MERGE (user:User {user_id: $user_id})
                ON CREATE SET user.created_at = datetime($now)
                SET user.updated_at = datetime($now),
                    user.oauth_display_name = coalesce($display_name, user.oauth_display_name),
                    user.oauth_email = coalesce($email, user.oauth_email),
                    user.email_normalized = coalesce($email_normalized, user.email_normalized),
                    user.email_verified = CASE
                        WHEN $email_normalized IS NOT NULL THEN true
                        ELSE coalesce(user.email_verified, false)
                    END
                MERGE (identity:OAuthIdentity {identity_key: $identity_key})
                ON CREATE SET identity.provider = $provider,
                              identity.provider_subject = $provider_subject,
                              identity.created_at = datetime($now)
                SET identity.updated_at = datetime($now)
                MERGE (user)-[:HAS_OAUTH_IDENTITY]->(identity)
                RETURN user.user_id AS user_id,
                       user.username AS username,
                       user.oauth_display_name AS display_name,
                       user.oauth_email AS email
                """,
                user_id=resolved_user_id,
                provider=provider,
                provider_subject=provider_subject,
                identity_key=identity_key,
                display_name=(display_name or "").strip() or None,
                email=normalized_email or None,
                email_normalized=normalized_email or None,
                now=now,
            ).single()
        if record is None:
            raise PasswordAuthError("建立快速登入會員失敗")
        account = {
            "user_id": record["user_id"],
            "username": record["username"],
            "display_name": record["display_name"],
            "email": record["email"],
        }
        if account["username"] is None:
            account["username"] = self._assign_generated_username(
                user_id=user_id,
                email=email,
                display_name=display_name,
            )
        return account

    def link_oauth_identity(
        self,
        *,
        user_id: str,
        provider: str,
        provider_subject: str,
        display_name: str = "",
        email: str = "",
        email_verified: bool = False,
    ) -> dict[str, Any]:
        if provider not in {"google", "line"}:
            raise PasswordAuthError("不支援的快速登入來源")
        if not user_id or not provider_subject:
            raise PasswordAuthError("快速登入資料不完整")

        self._ensure_constraints()
        identity_key = f"{provider}:{provider_subject}"
        normalized_email = normalize_email(email) if email_verified else ""
        now = datetime.now(timezone.utc).isoformat()
        with self.driver.session() as session:
            owner = session.run(
                """
                MATCH (owner:User)-[:HAS_OAUTH_IDENTITY]->(
                    identity:OAuthIdentity {identity_key: $identity_key}
                )
                RETURN owner.user_id AS user_id
                """,
                identity_key=identity_key,
            ).single()
            if owner is not None and owner["user_id"] != user_id:
                raise OAuthIdentityAlreadyLinkedError(
                    f"此 {provider.upper()} 帳號已綁定其他會員"
                )

            if normalized_email:
                email_owner = session.run(
                    """
                    MATCH (owner:User {email_normalized: $email})
                    RETURN owner.user_id AS user_id
                    """,
                    email=normalized_email,
                ).single()
                if email_owner is not None and email_owner["user_id"] != user_id:
                    raise EmailIdentityConflictError(
                        "此 Email 已屬於其他會員，請改以該會員登入"
                    )

            record = session.run(
                """
                MATCH (user:User {user_id: $user_id})
                SET user.updated_at = datetime($now),
                    user.oauth_display_name = coalesce(user.oauth_display_name, $display_name),
                    user.oauth_email = coalesce($email, user.oauth_email),
                    user.email_normalized = coalesce($email_normalized, user.email_normalized),
                    user.email_verified = CASE
                        WHEN $email_normalized IS NOT NULL THEN true
                        ELSE coalesce(user.email_verified, false)
                    END
                MERGE (identity:OAuthIdentity {identity_key: $identity_key})
                ON CREATE SET identity.provider = $provider,
                              identity.provider_subject = $provider_subject,
                              identity.created_at = datetime($now)
                SET identity.updated_at = datetime($now)
                MERGE (user)-[:HAS_OAUTH_IDENTITY]->(identity)
                RETURN user.user_id AS user_id
                """,
                user_id=user_id,
                identity_key=identity_key,
                provider=provider,
                provider_subject=provider_subject,
                display_name=(display_name or "").strip() or None,
                email=normalized_email or None,
                email_normalized=normalized_email or None,
                now=now,
            ).single()
        if record is None:
            raise AccountNotFoundError("找不到目前登入的會員")
        return self.get_user_account(user_id) or {"user_id": user_id}

    def unlink_oauth_identity(
        self,
        *,
        user_id: str,
        provider: str,
    ) -> dict[str, Any]:
        normalized_provider = (provider or "").strip().lower()
        account = self.get_user_account(user_id)
        if account is None:
            raise AccountNotFoundError("找不到目前登入的會員")

        ensure_oauth_unlink_allowed(
            providers=account["providers"],
            has_password=account["password_set"],
            provider=normalized_provider,
        )
        if normalized_provider not in account["providers"]:
            return account

        now = datetime.now(timezone.utc).isoformat()
        with self.driver.session() as session:
            session.run(
                """
                MATCH (user:User {user_id: $user_id})-[link:HAS_OAUTH_IDENTITY]->(
                    identity:OAuthIdentity {provider: $provider}
                )
                SET user.updated_at = datetime($now)
                DELETE link
                WITH identity
                OPTIONAL MATCH (:User)-[remaining:HAS_OAUTH_IDENTITY]->(identity)
                WITH identity, count(remaining) AS remaining_count
                FOREACH (
                    _ IN CASE WHEN remaining_count = 0 THEN [1] ELSE [] END |
                    DELETE identity
                )
                """,
                user_id=user_id,
                provider=normalized_provider,
                now=now,
            ).consume()

        updated_account = self.get_user_account(user_id)
        if updated_account is None:
            raise AccountNotFoundError("找不到目前登入的會員")
        return updated_account

    def get_user_account(self, user_id: str) -> dict[str, Any] | None:
        self._ensure_constraints()
        query = """
        MATCH (user:User {user_id: $user_id})
        OPTIONAL MATCH (user)-[:HAS_PASSWORD_IDENTITY]->(
            password_identity:PasswordIdentity
        )
        WITH user, password_identity
        OPTIONAL MATCH (user)-[:HAS_OAUTH_IDENTITY]->(
            oauth_identity:OAuthIdentity
        )
        RETURN user.user_id AS user_id,
               user.username AS username,
               user.username_changed_at AS username_changed_at,
               user.oauth_display_name AS display_name,
               user.oauth_email AS email,
               coalesce(user.email_verified, false) AS email_verified,
               password_identity IS NOT NULL AS password_set,
               [provider IN collect(DISTINCT oauth_identity.provider)
                WHERE provider IS NOT NULL] AS providers
        """
        with self.driver.session() as session:
            record = session.run(query, user_id=user_id).single()
        if record is None:
            return None
        changed_at_value = record["username_changed_at"]
        changed_at = (
            changed_at_value.to_native()
            if hasattr(changed_at_value, "to_native")
            else changed_at_value
        )
        change_available_at = (
            changed_at + USERNAME_CHANGE_COOLDOWN
            if isinstance(changed_at, datetime)
            else None
        )
        return {
            "user_id": record["user_id"],
            "username": record["username"],
            "display_name": record["display_name"],
            "email": record["email"],
            "email_verified": bool(record["email_verified"]),
            "password_set": bool(record["password_set"]),
            "providers": list(record["providers"] or []),
            "username_changed_at": (
                changed_at.isoformat()
                if isinstance(changed_at, datetime)
                else None
            ),
            "username_change_available_at": (
                change_available_at.isoformat()
                if change_available_at is not None
                else None
            ),
        }

    def set_initial_password(self, *, user_id: str, password: str) -> dict[str, str]:
        validate_password(password)
        self._ensure_constraints()
        now = datetime.now(timezone.utc).isoformat()
        encoded_password = hash_password(password)
        query = """
        MATCH (user:User {user_id: $user_id})
        WHERE user.username_normalized IS NOT NULL
        OPTIONAL MATCH (user)-[:HAS_PASSWORD_IDENTITY]->(
            existing_identity:PasswordIdentity
        )
        WITH user, existing_identity
        WHERE existing_identity IS NULL
        CREATE (identity:PasswordIdentity {
            username: user.username,
            username_normalized: user.username_normalized,
            password_hash: $password_hash,
            created_at: datetime($now),
            updated_at: datetime($now)
        })
        CREATE (user)-[:HAS_PASSWORD_IDENTITY]->(identity)
        RETURN user.user_id AS user_id, user.username AS username
        """
        try:
            with self.driver.session() as session:
                record = session.run(
                    query,
                    user_id=user_id,
                    password_hash=encoded_password,
                    now=now,
                ).single()
        except Neo4jError as error:
            error_code = getattr(error, "code", "") or ""
            if "ConstraintValidationFailed" in error_code:
                raise PasswordAlreadySetError("會員密碼已設定") from error
            raise

        if record is not None:
            return {"user_id": record["user_id"], "username": record["username"]}
        account = self.get_user_account(user_id)
        if account is None:
            raise AccountNotFoundError("找不到會員資料，請重新登入")
        if account["password_set"]:
            raise PasswordAlreadySetError("會員密碼已設定")
        raise PasswordAuthError("會員帳號尚未設定，無法建立密碼")

    def change_password(
        self,
        *,
        user_id: str,
        current_password: str,
        new_password: str,
        client_key: str = "unknown",
    ) -> dict[str, str]:
        validate_password(new_password)
        self._ensure_constraints()
        limiter_key = f"password-change:{client_key}:{user_id}"
        self._limiter.ensure_allowed(limiter_key)

        with self.driver.session() as session:
            record = session.run(
                """
                MATCH (user:User {user_id: $user_id})-[:HAS_PASSWORD_IDENTITY]->(
                    identity:PasswordIdentity
                )
                RETURN user.user_id AS user_id,
                       user.username AS username,
                       identity.password_hash AS password_hash
                """,
                user_id=user_id,
            ).single()
        if record is None:
            raise PasswordNotSetError("尚未設定會員密碼")
        if not verify_password(current_password or "", record["password_hash"]):
            self._limiter.record_failure(limiter_key)
            raise InvalidCredentialsError("原密碼不正確")

        encoded_password = hash_password(new_password)
        now = datetime.now(timezone.utc).isoformat()
        with self.driver.session() as session:
            updated = session.run(
                """
                MATCH (user:User {user_id: $user_id})-[:HAS_PASSWORD_IDENTITY]->(
                    identity:PasswordIdentity
                )
                SET identity.password_hash = $password_hash,
                    identity.updated_at = datetime($now),
                    user.updated_at = datetime($now)
                RETURN user.user_id AS user_id, user.username AS username
                """,
                user_id=user_id,
                password_hash=encoded_password,
                now=now,
            ).single()
        if updated is None:
            raise PasswordAuthError("變更會員密碼失敗")
        self._limiter.clear(limiter_key)
        return {"user_id": updated["user_id"], "username": updated["username"]}

    def verify_current_password(
        self,
        *,
        user_id: str,
        current_password: str,
        client_key: str = "unknown",
    ) -> None:
        limiter_key = f"password-verify:{client_key}:{user_id}"
        self._limiter.ensure_allowed(limiter_key)
        with self.driver.session() as session:
            record = session.run(
                """
                MATCH (:User {user_id: $user_id})-[:HAS_PASSWORD_IDENTITY]->(
                    identity:PasswordIdentity
                )
                RETURN identity.password_hash AS password_hash
                """,
                user_id=user_id,
            ).single()
        if record is None:
            raise PasswordNotSetError("尚未設定會員密碼")
        if not verify_password(current_password or "", record["password_hash"]):
            self._limiter.record_failure(limiter_key)
            raise InvalidCredentialsError("原密碼不正確")
        self._limiter.clear(limiter_key)

    def reset_password(self, *, user_id: str, new_password: str) -> dict[str, str]:
        validate_password(new_password)
        self._ensure_constraints()
        account = self.get_user_account(user_id)
        if account is None:
            raise AccountNotFoundError("找不到會員資料，請重新登入")

        encoded_password = hash_password(new_password)
        now = datetime.now(timezone.utc).isoformat()
        if account["password_set"]:
            query = """
            MATCH (user:User {user_id: $user_id})-[:HAS_PASSWORD_IDENTITY]->(
                identity:PasswordIdentity
            )
            SET identity.password_hash = $password_hash,
                identity.updated_at = datetime($now),
                user.updated_at = datetime($now)
            RETURN user.user_id AS user_id, user.username AS username
            """
        else:
            query = """
            MATCH (user:User {user_id: $user_id})
            CREATE (identity:PasswordIdentity {
                username: user.username,
                username_normalized: user.username_normalized,
                password_hash: $password_hash,
                created_at: datetime($now),
                updated_at: datetime($now)
            })
            CREATE (user)-[:HAS_PASSWORD_IDENTITY]->(identity)
            SET user.updated_at = datetime($now)
            RETURN user.user_id AS user_id, user.username AS username
            """
        with self.driver.session() as session:
            record = session.run(
                query,
                user_id=user_id,
                password_hash=encoded_password,
                now=now,
            ).single()
        if record is None:
            raise PasswordAuthError("重設會員密碼失敗")
        return {"user_id": record["user_id"], "username": record["username"]}

    def claim_username(self, *, user_id: str, username: str) -> dict[str, str]:
        normalized = validate_username(username)
        self._ensure_constraints()
        now = datetime.now(timezone.utc).isoformat()
        query = """
        MATCH (user:User {user_id: $user_id})
        WHERE user.username_normalized IS NULL
           OR user.username_normalized = $username
        SET user.username = $username,
            user.username_normalized = $username,
            user.updated_at = datetime($now)
        RETURN user.user_id AS user_id, user.username AS username
        """
        try:
            with self.driver.session() as session:
                record = session.run(
                    query,
                    user_id=user_id,
                    username=normalized,
                    now=now,
                ).single()
        except Neo4jError as error:
            error_code = getattr(error, "code", "") or ""
            if "ConstraintValidationFailed" in error_code:
                raise UsernameAlreadyExistsError("這個會員帳號已被使用") from error
            raise

        if record is not None:
            return {"user_id": record["user_id"], "username": record["username"]}

        account = self.get_user_account(user_id)
        if account is None:
            raise AccountNotFoundError("找不到快速登入會員資料，請重新登入")
        raise UsernameAlreadySetError("會員帳號已設定，不能再次變更")

    def change_username(self, *, user_id: str, username: str) -> dict[str, Any]:
        normalized = validate_username(username)
        self._ensure_constraints()
        now = datetime.now(timezone.utc)

        with self.driver.session() as session:
            current = session.run(
                """
                MATCH (user:User {user_id: $user_id})
                RETURN user.username AS username,
                       user.username_changed_at AS username_changed_at
                """,
                user_id=user_id,
            ).single()

        if current is None:
            raise AccountNotFoundError("找不到會員帳號")
        if (current["username"] or "").lower() == normalized:
            return self.get_user_account(user_id) or {
                "user_id": user_id,
                "username": normalized,
            }

        changed_at_value = current["username_changed_at"]
        last_changed_at = (
            changed_at_value.to_native()
            if hasattr(changed_at_value, "to_native")
            else changed_at_value
        )
        ensure_username_change_allowed(last_changed_at, now=now)

        query = """
        MATCH (user:User {user_id: $user_id})
        OPTIONAL MATCH (user)-[:HAS_PASSWORD_IDENTITY]->(
            identity:PasswordIdentity
        )
        SET user.username = $username,
            user.username_normalized = $username,
            user.username_changed_at = datetime($now),
            user.updated_at = datetime($now),
            identity.username = $username,
            identity.username_normalized = $username,
            identity.updated_at = datetime($now)
        RETURN user.user_id AS user_id
        """
        try:
            with self.driver.session() as session:
                updated = session.run(
                    query,
                    user_id=user_id,
                    username=normalized,
                    now=now.isoformat(),
                ).single()
        except Neo4jError as error:
            error_code = getattr(error, "code", "") or ""
            if "ConstraintValidationFailed" in error_code:
                raise UsernameAlreadyExistsError("這個會員帳號已被使用") from error
            raise

        if updated is None:
            raise AccountNotFoundError("找不到會員帳號")
        return self.get_user_account(user_id) or {
            "user_id": user_id,
            "username": normalized,
        }

    def login(
        self,
        *,
        username: str,
        password: str,
        client_key: str = "unknown",
    ) -> dict[str, str]:
        try:
            normalized = validate_username(username)
        except UsernameValidationError as error:
            raise InvalidCredentialsError("會員帳號或密碼不正確") from error

        limiter_key = f"{client_key}:{normalized}"
        self._limiter.ensure_allowed(limiter_key)
        self._ensure_constraints()

        query = """
        MATCH (user:User)-[:HAS_PASSWORD_IDENTITY]->(
            identity:PasswordIdentity {username_normalized: $username}
        )
        RETURN user.user_id AS user_id,
               user.username AS username,
               identity.password_hash AS password_hash
        """
        with self.driver.session() as session:
            record = session.run(query, username=normalized).single()

        encoded_hash = record["password_hash"] if record else self._dummy_hash
        if not verify_password(password or "", encoded_hash):
            self._limiter.record_failure(limiter_key)
            raise InvalidCredentialsError("會員帳號或密碼不正確")

        self._limiter.clear(limiter_key)
        return {"user_id": record["user_id"], "username": record["username"]}


_service_instance: PasswordAuthService | None = None
_service_lock = threading.Lock()


def create_password_auth_service() -> PasswordAuthService:
    global _service_instance
    if _service_instance is not None:
        return _service_instance
    with _service_lock:
        if _service_instance is None:
            if os.getenv("AUTH_STORAGE_BACKEND", "neo4j").strip().lower() == "postgres":
                from tools.auth.postgres_password_login import (
                    PostgresPasswordAuthService,
                )

                _service_instance = PostgresPasswordAuthService()
            else:
                from database.profile_repository import profile_repository

                _service_instance = PasswordAuthService(profile_repository.neo4j_driver)
    return _service_instance
