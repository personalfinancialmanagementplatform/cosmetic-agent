"""Disposable integration check for PostgreSQL member password authentication."""

from __future__ import annotations

import json
import secrets

from database.postgres.connection import postgres_connection
from database.postgres.repositories.oauth_identity import (
    PostgresOAuthIdentityRepository,
)
from database.postgres.repositories.password_auth import (
    PostgresPasswordAuthRepository,
)
from database.repositories.oauth_identity import OAuthIdentityInput
from database.repositories.password_auth import (
    EmailUnavailableError,
    InvalidCredentialsError,
    PasswordAlreadySetError,
)


def main() -> None:
    suffix = secrets.token_hex(5)
    local_username = f"member_{suffix}"[:20]
    local_email = f"member_{suffix}@example.test"
    oauth_email = f"oauth_password_{suffix}@example.test"
    original_password = "BlinkPass123"
    replacement_password = "BlinkPass456"
    created_user_ids = []

    password_repository = PostgresPasswordAuthRepository()
    oauth_repository = PostgresOAuthIdentityRepository()
    results: dict[str, object] = {}

    try:
        local_account = password_repository.register(
            username=local_username,
            verified_email=local_email,
            password=original_password,
        )
        created_user_ids.append(local_account.user_id)
        results["local_registration_active"] = local_account.account_status == "active"
        results["correct_password_login"] = (
            password_repository.authenticate(
                username=local_username,
                password=original_password,
            ).user_id
            == local_account.user_id
        )

        try:
            password_repository.authenticate(
                username=local_username,
                password="Incorrect123",
            )
        except InvalidCredentialsError:
            results["wrong_password_rejected"] = True
        else:
            results["wrong_password_rejected"] = False

        with postgres_connection() as connection:
            stored = connection.execute(
                "SELECT password_hash, hash_algorithm, failed_attempts "
                "FROM password_credentials WHERE user_id = %s",
                (local_account.user_id,),
            ).fetchone()
        results["argon2id_hash_only"] = (
            stored["hash_algorithm"] == "argon2id"
            and stored["password_hash"].startswith("$argon2id$")
            and original_password not in stored["password_hash"]
        )
        results["failed_attempt_persisted"] = stored["failed_attempts"] == 1

        password_repository.change_password(
            user_id=local_account.user_id,
            current_password=original_password,
            new_password=replacement_password,
        )
        results["changed_password_login"] = (
            password_repository.authenticate(
                username=local_username,
                password=replacement_password,
            ).user_id
            == local_account.user_id
        )

        oauth_account = oauth_repository.resolve_login(
            OAuthIdentityInput(
                provider="google",
                provider_subject=f"password-test-{suffix}",
                email=oauth_email,
                email_verified=True,
                display_name="Password Test",
            )
        )
        created_user_ids.append(oauth_account.user_id)
        password_repository.set_initial_password(
            user_id=oauth_account.user_id,
            new_password=original_password,
        )
        results["oauth_initial_password_login"] = (
            password_repository.authenticate(
                username=oauth_account.username,
                password=original_password,
            ).user_id
            == oauth_account.user_id
        )

        try:
            password_repository.set_initial_password(
                user_id=oauth_account.user_id,
                new_password=replacement_password,
            )
        except PasswordAlreadySetError:
            results["initial_password_one_time_only"] = True
        else:
            results["initial_password_one_time_only"] = False

        try:
            password_repository.register(
                username=f"other_{suffix}"[:20],
                verified_email=oauth_email,
                password=original_password,
            )
        except EmailUnavailableError:
            results["verified_email_unique"] = True
        else:
            results["verified_email_unique"] = False

        if not all(value is True for value in results.values()):
            raise AssertionError(results)
        print(json.dumps(results, ensure_ascii=False, sort_keys=True))
    finally:
        if created_user_ids:
            with postgres_connection() as connection:
                connection.execute(
                    "DELETE FROM users WHERE id = ANY(%s)",
                    (created_user_ids,),
                )


if __name__ == "__main__":
    main()
