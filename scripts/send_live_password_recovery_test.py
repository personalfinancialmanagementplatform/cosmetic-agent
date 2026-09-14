"""Send one real development password-recovery email to the approved address."""

from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from database.postgres.repositories.password_reset import PostgresPasswordResetRepository
from tools.auth.password_reset_mailer import SmtpPasswordResetMailer
from tools.auth.postgres_password_recovery import PostgresPasswordRecoveryService


RECIPIENT = "contributor-89aaeff4ceb0@example.invalid"
STATE_PATH = Path("/tmp/blinkai_live_recovery_test.json")


def main() -> None:
    if STATE_PATH.exists():
        raise SystemExit("尚有未完成的寄信測試，請先完成或清除")

    with postgres_connection() as connection:
        existing = connection.execute(
            "SELECT 1 FROM user_emails WHERE lower(email) = %s",
            (RECIPIENT,),
        ).fetchone()
    if existing:
        raise SystemExit("該 Email 已屬於現有開發帳號，為避免修改真實資料已停止")

    marker = uuid4().hex[:10]
    username = f"mailtest.{marker}"[:20]
    account = PostgresPasswordAuthRepository().register(
        username=username,
        verified_email=RECIPIENT,
        password="BlinkTest1234",
    )
    try:
        service = PostgresPasswordRecoveryService(
            repository=PostgresPasswordResetRepository(
                secret=os.environ["PASSWORD_RESET_SECRET"]
            ),
            mailer=SmtpPasswordResetMailer(),
        )
        result = service.request_code(email=RECIPIENT)
        STATE_PATH.write_text(
            json.dumps(
                {
                    "user_id": str(account.user_id),
                    "username": username,
                    "request_id": str(result.request_id),
                }
            ),
            encoding="utf-8",
        )
        STATE_PATH.chmod(0o600)
    except Exception:
        with postgres_connection() as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (account.user_id,))
        raise

    print("真實驗證信已寄出：sel***@gmail.com")
    print("驗證碼有效 10 分鐘，資料庫未儲存明碼")


if __name__ == "__main__":
    main()
