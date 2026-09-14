"""Isolated verified-email registration test with no network delivery."""

from __future__ import annotations

import os

os.environ["AUTH_STORAGE_BACKEND"] = "postgres"

from database.postgres.connection import postgres_connection
from database.postgres.repositories.email_registration import (
    PostgresEmailRegistrationRepository,
)
from database.repositories.email_registration import InvalidEmailRegistrationCodeError
from tools.auth.password_login import create_password_auth_service


EMAIL = "codex.registration@example.invalid"
USERNAME = "codex.reg_test"
PASSWORD = "BlinkTest1234"
SECRET = "codex-development-registration-secret"


def cleanup() -> None:
    with postgres_connection() as connection:
        connection.execute(
            "DELETE FROM users WHERE id IN ("
            "SELECT user_id FROM user_emails WHERE lower(email) = %s)",
            (EMAIL,),
        )
        connection.execute(
            "DELETE FROM email_verification_challenges WHERE lower(email) = %s",
            (EMAIL,),
        )


cleanup()
try:
    repository = PostgresEmailRegistrationRepository(secret=SECRET)
    dispatch = repository.issue(email=EMAIL)
    with postgres_connection() as connection:
        stored = connection.execute(
            "SELECT code_hash FROM email_verification_challenges WHERE id = %s",
            (dispatch.challenge_id,),
        ).fetchone()
    assert stored and stored["code_hash"] != dispatch.code

    try:
        repository.consume_and_register(
            challenge_id=dispatch.challenge_id,
            email=EMAIL,
            code="000000" if dispatch.code != "000000" else "999999",
            username=USERNAME,
            password=PASSWORD,
        )
    except InvalidEmailRegistrationCodeError:
        pass
    else:
        raise AssertionError("wrong registration code was accepted")

    account = repository.consume_and_register(
        challenge_id=dispatch.challenge_id,
        email=EMAIL,
        code=dispatch.code,
        username=USERNAME,
        password=PASSWORD,
    )
    logged_in = create_password_auth_service().login(
        username=USERNAME, password=PASSWORD
    )
    assert logged_in["user_id"] == str(account.user_id)

    try:
        repository.consume_and_register(
            challenge_id=dispatch.challenge_id,
            email=EMAIL,
            code=dispatch.code,
            username=USERNAME,
            password=PASSWORD,
        )
    except InvalidEmailRegistrationCodeError:
        pass
    else:
        raise AssertionError("registration code was reused")

    print("POSTGRES_EMAIL_REGISTRATION_OK")
    print("code_hash_only=ok")
    print("wrong_code=rejected")
    print("single_use=ok")
    print("verified_email_account=ok")
    print("password_login=ok")
finally:
    cleanup()
