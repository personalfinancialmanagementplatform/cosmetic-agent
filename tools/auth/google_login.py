import os
import secrets
import hashlib
from urllib.parse import urlencode

import requests


GOOGLE_AUTHORIZATION_ENDPOINT = (
    "https://accounts.google.com/o/oauth2/v2/auth"
)

GOOGLE_TOKEN_ENDPOINT = (
    "https://oauth2.googleapis.com/token"
)

GOOGLE_USERINFO_ENDPOINT = (
    "https://openidconnect.googleapis.com/v1/userinfo"
)


def _required_env(name: str) -> str:
    """
    取得必要環境變數。

    沒有設定時直接拋錯，避免 Google OAuth
    默默使用錯誤的 callback 或 secret。
    """
    value = os.getenv(name)

    if not value:
        raise RuntimeError(
            f"缺少必要環境變數：{name}"
        )

    return value


def create_google_state() -> str:
    """
    建立 OAuth state。

    state 用來避免 OAuth callback 被偽造，
    之後 callback 會和 HttpOnly cookie 比對。
    """
    return secrets.token_urlsafe(32)


def build_google_authorization_url(
    state: str,
    callback_url: str = "",
) -> str:
    """
    建立 Google OAuth 授權網址。
    """
    client_id = _required_env(
        "GOOGLE_CLIENT_ID"
    )

    callback_url = (
        callback_url.strip()
        or _required_env("GOOGLE_CALLBACK_URL")
    )

    params = {
        "client_id": client_id,
        "redirect_uri": callback_url,
        "response_type": "code",

        # 只要求登入需要的最小權限
        "scope": "openid email profile",

        "state": state,

        # 允許 Google 記住已經授權過的 scopes
        "include_granted_scopes": "true",

        # 每次顯示 Google 帳戶選擇器，
        # 測試不同帳戶比較方便
        "prompt": "select_account",
    }

    return (
        GOOGLE_AUTHORIZATION_ENDPOINT
        + "?"
        + urlencode(params)
    )


def exchange_google_code(
    code: str,
    callback_url: str = "",
) -> dict:
    """
    使用 Google callback 回傳的 authorization code
    換取 access token。
    """
    client_id = _required_env(
        "GOOGLE_CLIENT_ID"
    )

    client_secret = _required_env(
        "GOOGLE_CLIENT_SECRET"
    )

    callback_url = (
        callback_url.strip()
        or _required_env("GOOGLE_CALLBACK_URL")
    )

    response = requests.post(
        GOOGLE_TOKEN_ENDPOINT,
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": callback_url,
            "grant_type": "authorization_code",
        },
        timeout=15,
    )

    if not response.ok:
        raise RuntimeError(
            "Google token exchange 失敗："
            f"{response.status_code} "
            f"{response.text}"
        )

    return response.json()


def get_google_profile(
    access_token: str,
) -> dict:
    """
    使用 access token 取得 Google UserInfo。

    預期可以取得：
    - sub
    - name
    - email
    - picture
    - email_verified
    """
    response = requests.get(
        GOOGLE_USERINFO_ENDPOINT,
        headers={
            "Authorization":
                f"Bearer {access_token}"
        },
        timeout=15,
    )

    if not response.ok:
        raise RuntimeError(
            "取得 Google UserInfo 失敗："
            f"{response.status_code} "
            f"{response.text}"
        )

    return response.json()


def create_blink_user_id_from_google(
    google_user_id: str,
) -> str:
    """
    將 Google 的 sub 轉成 BLINK 自己的 user_id。

    不直接把 Google sub 暴露給前端。
    """
    raw_identity = (
        f"google:{google_user_id}"
    )

    digest = hashlib.sha256(
        raw_identity.encode("utf-8")
    ).hexdigest()

    return f"user_{digest[:24]}"


def build_frontend_google_success_url(
    user_id: str,
    display_name: str,
    email: str = "",
) -> str:
    """
    Google 登入成功後，產生返回前端的網址。
    """
    frontend_url = _required_env(
        "FRONTEND_GOOGLE_SUCCESS_URL"
    )

    params = {
        "user_id": user_id,
        "display_name": display_name,
    }

    if email:
        params["email"] = email

    return (
        frontend_url
        + "?"
        + urlencode(params)
    )
