import hashlib
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict


# =========================================================
# LINE Login Configuration
# =========================================================

LINE_CHANNEL_ID = os.getenv(
    "LINE_CHANNEL_ID",
    "",
).strip()

LINE_CHANNEL_SECRET = os.getenv(
    "LINE_CHANNEL_SECRET",
    "",
).strip()


# 這個網址必須和 LINE Developers Console
# → LINE Login
# → Callback URL
# 完全一致。
LINE_CALLBACK_URL = os.getenv(
    "LINE_CALLBACK_URL",
    "http://localhost:8010/api/auth/line/callback",
).strip()


# LINE 登入成功後，
# 後端最後把瀏覽器送回前端。
FRONTEND_LINE_SUCCESS_URL = os.getenv(
    "FRONTEND_LINE_SUCCESS_URL",
    "http://localhost:3000/login/line-success",
).strip()


# =========================================================
# LINE Endpoints
# =========================================================

LINE_AUTHORIZE_URL = (
    "https://access.line.me/oauth2/v2.1/authorize"
)

LINE_TOKEN_URL = (
    "https://api.line.me/oauth2/v2.1/token"
)

LINE_PROFILE_URL = (
    "https://api.line.me/v2/profile"
)


# =========================================================
# Configuration Check
# =========================================================

def validate_line_config() -> None:
    """
    確認 LINE Login 必要設定存在。
    """

    if not LINE_CHANNEL_ID:
        raise RuntimeError(
            "找不到 LINE_CHANNEL_ID"
        )

    if not LINE_CHANNEL_SECRET:
        raise RuntimeError(
            "找不到 LINE_CHANNEL_SECRET"
        )

    if not LINE_CALLBACK_URL:
        raise RuntimeError(
            "找不到 LINE_CALLBACK_URL"
        )


# =========================================================
# State
# =========================================================

def create_line_state() -> str:
    """
    建立每次登入都不同的 OAuth state。

    用來防止 CSRF。
    """

    return secrets.token_urlsafe(32)


# =========================================================
# Authorization URL
# =========================================================

def build_line_authorization_url(
    state: str,
    callback_url: str = "",
) -> str:
    """
    建立 LINE Login authorization URL。

    bot_prompt=normal：
    如果 LINE Login Channel 已經連結
    LINE Official Account，
    LINE 授權頁會提供加入好友選項。
    """

    validate_line_config()
    resolved_callback_url = (
        callback_url.strip()
        or LINE_CALLBACK_URL
    )

    params = {
        "response_type": "code",

        "client_id":
            LINE_CHANNEL_ID,

        "redirect_uri":
            resolved_callback_url,

        "state":
            state,

        # profile:
        # 之後可透過 /v2/profile
        # 取得 LINE user ID / display name / picture
        #
        # openid:
        # LINE 會回傳 ID token
        "scope":
            "profile openid",

        # 顯示加入 BLINK AI
        # LINE 官方帳號的選項
        "bot_prompt":
            "normal",
    }

    return (
        LINE_AUTHORIZE_URL
        + "?"
        + urllib.parse.urlencode(
            params
        )
    )


# =========================================================
# HTTP Helper
# =========================================================

def _read_json_response(
    response,
) -> Dict[str, Any]:
    raw = response.read().decode(
        "utf-8"
    )

    if not raw:
        return {}

    return json.loads(raw)


# =========================================================
# Exchange Authorization Code
# =========================================================

def exchange_line_code(
    code: str,
    callback_url: str = "",
) -> Dict[str, Any]:
    """
    使用 LINE callback 收到的 code
    向 LINE 換 access token。
    """

    validate_line_config()
    resolved_callback_url = (
        callback_url.strip()
        or LINE_CALLBACK_URL
    )

    if not code:
        raise ValueError(
            "LINE authorization code 不可為空"
        )

    body = urllib.parse.urlencode(
        {
            "grant_type":
                "authorization_code",

            "code":
                code,

            "redirect_uri":
                resolved_callback_url,

            "client_id":
                LINE_CHANNEL_ID,

            "client_secret":
                LINE_CHANNEL_SECRET,
        }
    ).encode(
        "utf-8"
    )

    request = urllib.request.Request(
        LINE_TOKEN_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type":
                "application/x-www-form-urlencoded",
        },
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=15,
        ) as response:
            result = (
                _read_json_response(
                    response
                )
            )

    except urllib.error.HTTPError as error:
        error_body = (
            error.read()
            .decode(
                "utf-8",
                errors="replace",
            )
        )

        raise RuntimeError(
            "LINE token exchange 失敗："
            + error_body
        ) from error

    except urllib.error.URLError as error:
        raise RuntimeError(
            "無法連線至 LINE token API："
            + str(error.reason)
        ) from error

    access_token = (
        result.get(
            "access_token"
        )
    )

    if not access_token:
        raise RuntimeError(
            "LINE token API 未回傳 access_token"
        )

    return result


# =========================================================
# Get LINE Profile
# =========================================================

def get_line_profile(
    access_token: str,
) -> Dict[str, Any]:
    """
    使用 access token
    取得 LINE 使用者基本資料。
    """

    if not access_token:
        raise ValueError(
            "LINE access token 不可為空"
        )

    request = urllib.request.Request(
        LINE_PROFILE_URL,
        method="GET",
        headers={
            "Authorization":
                f"Bearer {access_token}",
        },
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=15,
        ) as response:
            profile = (
                _read_json_response(
                    response
                )
            )

    except urllib.error.HTTPError as error:
        error_body = (
            error.read()
            .decode(
                "utf-8",
                errors="replace",
            )
        )

        raise RuntimeError(
            "取得 LINE profile 失敗："
            + error_body
        ) from error

    except urllib.error.URLError as error:
        raise RuntimeError(
            "無法連線至 LINE Profile API："
            + str(error.reason)
        ) from error

    line_user_id = (
        profile.get(
            "userId"
        )
    )

    if not line_user_id:
        raise RuntimeError(
            "LINE Profile API 未回傳 userId"
        )

    return profile


# =========================================================
# BLINK User ID
# =========================================================

def create_blink_user_id_from_line(
    line_user_id: str,
) -> str:
    """
    將 LINE user ID 轉換為穩定的
    BLINK user_id。

    不直接把 LINE user ID 暴露給前端。

    相同 LINE 帳號每次登入，
    都會產生相同 BLINK user_id。
    """

    if not line_user_id:
        raise ValueError(
            "line_user_id 不可為空"
        )

    digest = hashlib.sha256(
        (
            "line:"
            + line_user_id
        ).encode(
            "utf-8"
        )
    ).hexdigest()

    return (
        "user_"
        + digest[:24]
    )


# =========================================================
# Frontend Success URL
# =========================================================

def build_frontend_success_url(
    user_id: str,
    display_name: str = "",
) -> str:
    """
    LINE 驗證完成後，
    回到 Next.js 前端。

    MVP 先帶 user_id 回前端。
    """

    params = {
        "user_id":
            user_id,
    }

    if display_name:
        params[
            "display_name"
        ] = display_name

    return (
        FRONTEND_LINE_SUCCESS_URL
        + "?"
        + urllib.parse.urlencode(
            params
        )
    )
