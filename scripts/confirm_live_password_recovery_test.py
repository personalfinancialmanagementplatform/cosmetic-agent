"""Confirm the real recovery email without echoing the one-time code."""

from __future__ import annotations

import getpass
import json
import os
from pathlib import Path
from uuid import UUID

from database.postgres.connection import postgres_connection
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from database.postgres.repositories.password_reset import PostgresPasswordResetRepository
from tools.auth.password_reset_mailer import RecordingPasswordResetMailer
from tools.auth.postgres_password_recovery import PostgresPasswordRecoveryService


STATE_PATH = Path("/tmp/blinkai_live_recovery_test.json")


def main() -> None:
    if not STATE_PATH.exists():
        raise SystemExit("找不到待確認的寄信測試")
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    code = getpass.getpass("請輸入信件內的 6 位驗證碼（畫面不會顯示）：").strip()
    service = PostgresPasswordRecoveryService(
        repository=PostgresPasswordResetRepository(
            secret=os.environ["PASSWORD_RESET_SECRET"]
        ),
        mailer=RecordingPasswordResetMailer(),
    )
    user_id = UUID(state["user_id"])
    try:
        recovered_user_id = service.confirm_code(
            request_id=UUID(state["request_id"]),
            code=code,
            new_password="BlinkNew1234",
        )
        assert recovered_user_id == user_id
        account = PostgresPasswordAuthRepository().authenticate(
            username=state["username"],
            password="BlinkNew1234",
        )
        assert account.user_id == user_id
        print("真實 Email 驗證、密碼重設與新密碼登入全部通過")
    finally:
        with postgres_connection() as connection:
            connection.execute("DELETE FROM users WHERE id = %s", (user_id,))
        STATE_PATH.unlink(missing_ok=True)
        print("臨時測試會員與驗證資料已刪除")


if __name__ == "__main__":
    main()
