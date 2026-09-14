"""Isolated Step 6 smoke test; creates and removes one development user."""

from __future__ import annotations

import os

os.environ["AUTH_STORAGE_BACKEND"] = "postgres"

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from tools.auth.auth_session import create_auth_session_service
from tools.auth.password_login import InvalidCredentialsError, create_password_auth_service


USERNAME = "codex.step6_test"
EMAIL = "codex.step6@example.invalid"
PASSWORD = "BlinkTest1234"


def cleanup() -> None:
    with postgres_connection() as connection:
        connection.execute(
            "DELETE FROM users WHERE id IN ("
            "SELECT user_id FROM user_emails WHERE lower(email) = %s)",
            (EMAIL,),
        )


cleanup()
try:
    created = PostgresPasswordAuthRepository().register(
        username=USERNAME,
        verified_email=EMAIL,
        password=PASSWORD,
    )
    service = create_password_auth_service()
    assert service.__class__.__name__ == "PostgresPasswordAuthService"
    logged_in = service.login(username=USERNAME, password=PASSWORD)
    assert logged_in["user_id"] == str(created.user_id)

    try:
        service.login(username=USERNAME, password="wrong")
    except InvalidCredentialsError:
        pass
    else:
        raise AssertionError("wrong password was accepted")

    google = service.ensure_oauth_user(
        user_id="ignored-legacy-id",
        provider="google",
        provider_subject="codex-step6-google",
        display_name="Step 6 Test",
        email=EMAIL,
        email_verified=True,
    )
    assert google["user_id"] == str(created.user_id)
    line = service.link_oauth_identity(
        user_id=str(created.user_id),
        provider="line",
        provider_subject="codex-step6-line",
        display_name="Step 6 Test",
    )
    assert line["user_id"] == str(created.user_id)
    assert set(line["providers"]) == {"google", "line"}

    sessions = create_auth_session_service()
    assert sessions.__class__.__name__ == "PostgresAuthSessionService"
    token = sessions.create(
        user_id=str(created.user_id),
        auth_method="password",
        client_ip="127.0.0.1",
        user_agent="codex-step6-test",
    )
    session = sessions.authenticate(token)
    assert session["user_id"] == str(created.user_id)
    assert session["auth_method"] == "password"
    sessions.revoke(token)
    try:
        sessions.authenticate(token)
    except Exception:
        pass
    else:
        raise AssertionError("revoked session was accepted")

    print("POSTGRES_AUTH_ADAPTER_OK")
    print("password_login=ok")
    print("wrong_password=rejected")
    print("verified_email_merge=ok")
    print("profile_line_link=ok")
    print("postgres_session=ok")
finally:
    cleanup()
