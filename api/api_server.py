"""BLINK AI 後端 API — FastAPI 包裝 MAS（第一段：welcome/chat/session）"""
import sys
sys.path.insert(0, '/var/lib/jenkins/tomod/cosmetic-agent')
import secrets
from uuid import uuid4

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from typing import Optional, Dict

from agents.root.orchestrator import RootAgentOrchestrator
from core.observability import install_observability

from tools.auth.line_login import (
    create_line_state,
    build_line_authorization_url,
    exchange_line_code,
    get_line_profile,
    create_blink_user_id_from_line,
    build_frontend_success_url,
)

from tools.auth.google_login import (
    create_google_state,
    build_google_authorization_url,
    exchange_google_code,
    get_google_profile,
    create_blink_user_id_from_google,
    build_frontend_google_success_url,
)
from tools.auth.password_login import (
    AccountNotFoundError,
    InvalidCredentialsError,
    LoginRateLimitedError,
    PasswordAuthError,
    PasswordValidationError,
    UsernameAlreadyExistsError,
    UsernameAlreadySetError,
    UsernameValidationError,
    create_password_auth_service,
)
from tools.auth.oauth_onboarding import (
    ONBOARDING_COOKIE_NAME,
    ONBOARDING_TOKEN_TTL_SECONDS,
    OnboardingTokenError,
    build_onboarding_url,
    issue_onboarding_token,
    onboarding_cookie_samesite,
    onboarding_cookie_secure,
    verify_onboarding_token,
)

# ── skin_tracking 新架構組裝（同學的 composition 層）──
try:
    from agents.skin_tracking.composition import build_skin_tracking_from_env
    from agents.skin_tracking import tracking_agent as _skin_ta
    _skin_components = build_skin_tracking_from_env(
        env_file='/var/lib/jenkins/tomod/cosmetic-agent/.env')
    _skin_ta.configure(_skin_components.extractor, _skin_components.store)
    print("[INIT] skin_tracking 組裝完成（composition 層）")
except Exception as _e:
    print(f"[WARNING] skin_tracking 組裝失敗（膚況功能將不可用）：{_e}")
from agents.skin_tracking.fastapi_integration import install_skin_tracking
from tools.user.quiz_analysis_tool import (
    get_quiz_questions,

    record_quiz_result,
    get_latest_quiz_result,
)

app = FastAPI(title="BLINK AI MAS API", version="0.1")
install_skin_tracking(app)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:13001",
        "http://127.0.0.1:13001",
        "https://blinkai.tw",
        "https://www.blinkai.tw",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_sessions = {}

install_observability(
    app,
    session_count_provider=lambda: len(_sessions),
)


def normalize_conversation_id(
    conversation_id: Optional[str],
) -> str:
    value = (
        conversation_id
        or "default"
    ).strip()

    return value or "default"


def get_agent(
    user_id: str,
    conversation_id: str = "default",
) -> RootAgentOrchestrator:
    conversation_id = (
        normalize_conversation_id(
            conversation_id
        )
    )

    session_key = (
        user_id,
        conversation_id,
    )

    if session_key not in _sessions:
        _sessions[session_key] = (
            RootAgentOrchestrator(
                user_id=user_id,
                conversation_id=
                    conversation_id,
            )
        )

    return _sessions[session_key]
def get_agent_with_profile(
    user_id: str,
    conversation_id: str = "default",
) -> RootAgentOrchestrator:
    """
    取得 Agent 前，從 Neo4j 載入使用者 Profile。

    Neo4j 是 Profile 的正式資料來源；
    Agent Memory 負責讓本次回答考量膚質與過敏原。
    """
    if (
        not user_id
        or user_id == "anonymous"
    ):
        raise HTTPException(
            status_code=400,
            detail="缺少 user_id 或 session_id",
        )

    agent = get_agent(
        user_id=user_id,
        conversation_id=
            conversation_id,
    )

    try:
        from database.profile_repository import (
            profile_repository,
        )

        profile = profile_repository.get_profile(
            user_id=user_id,
        )

        if profile:
            skin_type = profile.get(
                "skinType",
                "",
            )

            allergens = profile.get(
                "allergens",
                [],
            ) or []

            agent.memory.set(
                "skin_type",
                skin_type,
            )

            agent.memory.set(
                "disliked_ingredients",
                allergens,
            )

            print(
                "[profile_context] "
                f"已載入 user_id={user_id} 的 Profile"
            )
        else:
            print(
                "[profile_context] "
                f"找不到 user_id={user_id} 的 Profile"
            )

    except Exception as error:
        # Neo4j 暫時失敗時仍允許聊天，但會記錄錯誤
        print(
            "[profile_context] "
            f"載入 Profile 失敗：{error}"
        )

    return agent


class PasswordLoginRequest(BaseModel):
    username: str
    password: str


class PasswordRegisterRequest(BaseModel):
    username: str
    password: str


class UsernameClaimRequest(BaseModel):
    username: str


class ChatRequest(BaseModel):
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    conversation_id: Optional[str] = "default"
    message: str
    flow: Optional[str] = None

    @property
    def uid(self) -> str:
        return (
            self.user_id
            or self.session_id
            or "anonymous"
        )

    @property
    def cid(self) -> str:
        return normalize_conversation_id(
            self.conversation_id
        )


class ConversationCreateRequest(
    BaseModel
):
    user_id: str


def _stage_to_route(stage: str) -> str:
    """把後端 stage 映射成前端的 RootRoute"""
    if stage.startswith("skin_tracking"):
        return "skin_record"
    if stage.startswith(("clarification", "pain_gain")):
        return "clarify"
    if stage.startswith("guarded"):
        return "clarify"
    return "product_search"


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "sessions": len(_sessions)}


@app.get("/api/v1/welcome")
def welcome(user_id: str = "anonymous"):
    return get_agent(user_id).get_welcome()


@app.post("/api/auth/identity")
def create_login_identity():
    raise HTTPException(
        status_code=410,
        detail="舊版 Email 假登入已停用，請使用會員帳號登入",
    )


@app.post("/api/auth/password/register")
def register_password_account(req: PasswordRegisterRequest):
    try:
        account = create_password_auth_service().register(
            username=req.username,
            password=req.password,
        )
    except UsernameValidationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except PasswordValidationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except UsernameAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except PasswordAuthError as error:
        raise HTTPException(status_code=500, detail="建立會員帳號失敗") from error

    return {"ok": True, **account}


@app.post("/api/auth/password/login")
def login_password_account(req: PasswordLoginRequest, request: Request):
    client_host = request.client.host if request.client else "unknown"
    try:
        account = create_password_auth_service().login(
            username=req.username,
            password=req.password,
            client_key=client_host,
        )
    except LoginRateLimitedError as error:
        raise HTTPException(status_code=429, detail=str(error)) from error
    except InvalidCredentialsError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
    except PasswordAuthError as error:
        raise HTTPException(status_code=500, detail="會員登入服務暫時無法使用") from error

    return {"ok": True, **account}

# =========================================================
# LINE Login
# =========================================================

@app.get("/api/auth/username/availability")
def check_username_availability(username: str):
    try:
        available = create_password_auth_service().is_username_available(username)
    except UsernameValidationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {"ok": True, "available": available}


def _read_onboarding_payload(request: Request):
    token = request.cookies.get(ONBOARDING_COOKIE_NAME, "")
    try:
        return verify_onboarding_token(token)
    except OnboardingTokenError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@app.get("/api/auth/onboarding/status")
def get_oauth_onboarding_status(request: Request, response: Response):
    payload = _read_onboarding_payload(request)
    account = create_password_auth_service().get_user_account(payload["user_id"])
    if account is None:
        raise HTTPException(status_code=404, detail="找不到快速登入會員資料，請重新登入")
    if account["username"]:
        response.delete_cookie(key=ONBOARDING_COOKIE_NAME, path="/")
    return {"ok": True, "provider": payload["provider"], **account}


@app.post("/api/auth/onboarding/username")
def claim_oauth_username(
    req: UsernameClaimRequest,
    request: Request,
    response: Response,
):
    payload = _read_onboarding_payload(request)
    try:
        account = create_password_auth_service().claim_username(
            user_id=payload["user_id"],
            username=req.username,
        )
    except UsernameValidationError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except UsernameAlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except UsernameAlreadySetError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AccountNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except PasswordAuthError as error:
        raise HTTPException(status_code=500, detail="會員帳號設定服務暫時無法使用") from error

    response.delete_cookie(key=ONBOARDING_COOKIE_NAME, path="/")
    return {"ok": True, **account}


@app.get("/api/auth/line/login")
def line_login():
    """
    開始 LINE Login。
    """

    try:
        state = (
            create_line_state()
        )

        authorization_url = (
            build_line_authorization_url(
                state=state
            )
        )

        response = RedirectResponse(
            url=authorization_url,
            status_code=302,
        )

        # 將 state 暫存在 HttpOnly cookie。
        #
        # LINE 完成登入後，
        # callback 回來時再進行比對。
        response.set_cookie(
            key=
                "blink_line_oauth_state",

            value=
                state,

            httponly=
                True,

            secure=
                False,

            samesite=
                "lax",

            max_age=
                600,

            path=
                "/",
        )

        return response

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=
                f"啟動 LINE Login 失敗：{error}",
        )


# =========================================================
# LINE Login Callback
# =========================================================

@app.get("/api/auth/line/callback")
def line_login_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
):
    """
    LINE Login 完成後 callback。

    1. 驗證 state
    2. code 換 access token
    3. 取得 LINE profile
    4. 建立 BLINK user_id
    5. Redirect 回前端
    """

    if error:
        raise HTTPException(
            status_code=400,
            detail=(
                "LINE Login 被取消或失敗："
                + (
                    error_description
                    or error
                )
            ),
        )

    if not code:
        raise HTTPException(
            status_code=400,
            detail=
                "LINE callback 缺少 code",
        )

    if not state:
        raise HTTPException(
            status_code=400,
            detail=
                "LINE callback 缺少 state",
        )

    expected_state = (
        request.cookies.get(
            "blink_line_oauth_state"
        )
    )

    if (
        not expected_state
        or not secrets.compare_digest(
            expected_state,
            state,
        )
    ):
        raise HTTPException(
            status_code=400,
            detail=
                "LINE Login state 驗證失敗",
        )

    try:
        token_result = (
            exchange_line_code(
                code=code
            )
        )

        access_token = (
            token_result[
                "access_token"
            ]
        )

        profile = (
            get_line_profile(
                access_token=
                    access_token
            )
        )

        line_user_id = (
            profile[
                "userId"
            ]
        )

        display_name = (
            profile.get(
                "displayName",
                "",
            )
        )

        user_id = (
            create_blink_user_id_from_line(
                line_user_id=
                    line_user_id
            )
        )

        account = create_password_auth_service().ensure_oauth_user(
            user_id=user_id,
            provider="line",
            provider_subject=line_user_id,
            display_name=display_name,
        )
        onboarding_token = issue_onboarding_token(
            user_id=user_id,
            provider="line",
        )
        frontend_url = build_frontend_success_url(
            user_id=user_id,
            display_name=display_name,
        )

        response = RedirectResponse(
            url=frontend_url,
            status_code=302,
        )

        response.set_cookie(
            key=ONBOARDING_COOKIE_NAME,
            value=onboarding_token,
            max_age=ONBOARDING_TOKEN_TTL_SECONDS,
            httponly=True,
            secure=onboarding_cookie_secure(request.url.hostname or ""),
            samesite=onboarding_cookie_samesite(request.url.hostname or ""),
            path="/",
        )

        response.delete_cookie(
            key=
                "blink_line_oauth_state",

            path=
                "/",
        )

        return response

    except HTTPException:
        raise

    except Exception as callback_error:
        raise HTTPException(
            status_code=500,
            detail=(
                "LINE Login callback 處理失敗："
                + str(
                    callback_error
                )
            ),
        )

# =========================================================
# Google Login
# =========================================================

@app.get("/api/auth/google/login")
def google_login():
    """
    開始 Google OAuth Login。
    """

    try:
        state = create_google_state()

        authorization_url = (
            build_google_authorization_url(
                state=state
            )
        )

        response = RedirectResponse(
            url=authorization_url,
            status_code=302,
        )

        # 儲存 OAuth state。
        #
        # localhost 開發環境使用 secure=False。
        # 正式 HTTPS 上線後應改成 secure=True。
        response.set_cookie(
            key="google_oauth_state",
            value=state,
            httponly=True,
            secure=False,
            samesite="lax",
            max_age=600,
            path="/",
        )

        return response

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "啟動 Google Login 失敗："
                f"{error}"
            ),
        )


# =========================================================
# Google Login Callback
# =========================================================

@app.get("/api/auth/google/callback")
def google_login_callback(
    request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    error_description: Optional[str] = None,
):
    """
    Google OAuth callback。

    流程：
    1. 檢查 Google 是否回傳錯誤
    2. 驗證 state
    3. authorization code 換 access token
    4. 取得 Google UserInfo
    5. 建立 BLINK user_id
    6. Redirect 回前端
    """

    if error:
        raise HTTPException(
            status_code=400,
            detail=(
                "Google Login 被取消或失敗："
                + (
                    error_description
                    or error
                )
            ),
        )

    if not code:
        raise HTTPException(
            status_code=400,
            detail=(
                "Google callback "
                "缺少 authorization code"
            ),
        )

    cookie_state = request.cookies.get(
        "google_oauth_state"
    )

    if (
        not cookie_state
        or not state
        or not secrets.compare_digest(
            cookie_state,
            state,
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="Google OAuth state 驗證失敗",
        )

    try:
        token_result = exchange_google_code(
            code=code
        )

        access_token = token_result.get(
            "access_token"
        )

        if not access_token:
            raise RuntimeError(
                "Google 沒有回傳 access_token"
            )

        profile = get_google_profile(
            access_token=access_token
        )

        google_user_id = profile.get("sub")

        if not google_user_id:
            raise RuntimeError(
                "Google UserInfo 缺少 sub"
            )

        user_id = (
            create_blink_user_id_from_google(
                google_user_id
            )
        )

        display_name = (
            profile.get("name")
            or profile.get("email")
            or "Google 使用者"
        )

        email = (
            profile.get("email")
            or ""
        )

        account = create_password_auth_service().ensure_oauth_user(
            user_id=user_id,
            provider="google",
            provider_subject=google_user_id,
            display_name=display_name,
            email=email,
        )
        onboarding_token = issue_onboarding_token(
            user_id=user_id,
            provider="google",
        )
        frontend_url = build_frontend_google_success_url(
            user_id=user_id,
            display_name=display_name,
            email=email,
        )

        response = RedirectResponse(
            url=frontend_url,
            status_code=302,
        )

        response.set_cookie(
            key=ONBOARDING_COOKIE_NAME,
            value=onboarding_token,
            max_age=ONBOARDING_TOKEN_TTL_SECONDS,
            httponly=True,
            secure=onboarding_cookie_secure(request.url.hostname or ""),
            samesite=onboarding_cookie_samesite(request.url.hostname or ""),
            path="/",
        )

        response.delete_cookie(
            key="google_oauth_state",
            path="/",
        )

        return response

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "Google Login callback 失敗："
                f"{error}"
            ),
        )

@app.get("/api/conversations")
def list_conversations(
    user_id: str,
):
    if (
        not user_id
        or user_id == "anonymous"
    ):
        raise HTTPException(
            status_code=400,
            detail="缺少登入 user_id",
        )

    try:
        agent = get_agent(
            user_id=user_id,
            conversation_id="default",
        )

        conversations = (
            agent.memory
            .list_conversations()
        )

        return {
            "ok": True,
            "user_id": user_id,
            "conversations":
                conversations,
        }

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=(
                "讀取對話清單失敗："
                f"{error}"
            ),
        )


@app.post("/api/conversations")
def create_conversation(
    request:
        ConversationCreateRequest,
):
    user_id = (
        request.user_id
        or ""
    ).strip()

    if (
        not user_id
        or user_id == "anonymous"
    ):
        raise HTTPException(
            status_code=400,
            detail="缺少登入 user_id",
        )

    conversation_id = (
        uuid4().hex
    )

    try:
        agent = get_agent(
            user_id=user_id,
            conversation_id=
                conversation_id,
        )

        agent.memory.touch_conversation()

        conversations = (
            agent.memory
            .list_conversations()
        )

        conversation = next(
            (
                item
                for item
                in conversations
                if item.get(
                    "conversation_id"
                )
                == conversation_id
            ),
            {
                "conversation_id":
                    conversation_id,

                "title":
                    "新對話",
            },
        )

        return {
            "ok": True,
            "conversation":
                conversation,
        }

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=(
                "建立對話失敗："
                f"{error}"
            ),
        )


@app.delete(
    "/api/conversations/{conversation_id}"
)
def delete_conversation(
    conversation_id: str,
    user_id: str,
):
    """
    刪除登入使用者的指定對話。
    """

    normalized_user_id = (
        user_id
        or ""
    ).strip()

    if (
        not normalized_user_id
        or normalized_user_id
        == "anonymous"
    ):
        raise HTTPException(
            status_code=400,
            detail="缺少登入 user_id",
        )

    normalized_conversation_id = (
        normalize_conversation_id(
            conversation_id
        )
    )

    session_key = (
        normalized_user_id,
        normalized_conversation_id,
    )

    try:
        agent = get_agent(
            user_id=
                normalized_user_id,

            conversation_id=
                normalized_conversation_id,
        )

        deleted = (
            agent.memory
            .delete_conversation(
                normalized_conversation_id
            )
        )

        _sessions.pop(
            session_key,
            None,
        )

        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="找不到指定的對話",
            )

        return {
            "ok": True,

            "user_id":
                normalized_user_id,

            "conversation_id":
                normalized_conversation_id,

            "message":
                "對話已刪除",
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=(
                "刪除 GetZep 對話失敗："
                f"{error}"
            ),
        )


@app.get("/api/chat/history")
def chat_history(
    user_id: str,
    conversation_id: str = "default",
    lastn: int = 100,
):
    if (
        not user_id
        or user_id == "anonymous"
    ):
        raise HTTPException(
            status_code=400,
            detail="缺少登入 user_id",
        )

    try:
        agent = get_agent(
            user_id=user_id,
            conversation_id=
                conversation_id,
        )

        messages = (
            agent.memory
            .get_history(
                lastn=lastn
            )
        )

        return {
            "ok": True,
            "user_id":
                user_id,

            "conversation_id":
                conversation_id,

            "messages":
                messages,
        }

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=(
                "讀取 GetZep 對話失敗："
                f"{error}"
            ),
        )


@app.post("/api/v1/chat")
def chat(
    req: ChatRequest,
):
    agent = get_agent_with_profile(
        user_id=req.uid,
        conversation_id=req.cid,
    )

    if (
        req.flow == "skin_record"
        and not agent.state.history
    ):
        agent.process(
            "cycle_skin_tracking"
        )

    return agent.process(
        req.message
    )


@app.post("/api/chat/message")
def chat_message(
    req: ChatRequest,
):
    """
    前端統一聊天入口。

    user_id：
        登入帳號。

    conversation_id：
        目前獨立對話。
    """

    agent = get_agent_with_profile(
        user_id=req.uid,
        conversation_id=req.cid,
    )

    if (
        req.flow in (
            "skin_record",
            "skin_consult",
        )
        and not agent.state.history
    ):
        agent.process(
            "cycle_skin_tracking"
        )

    result = agent.process(
        req.message
    )

    if isinstance(
        result.get("reply"),
        str,
    ):
        result["reply"] = (
            result["reply"]
            .replace(
                "**",
                "",
            )
        )

    result["route"] = (
        _stage_to_route(
            result.get(
                "stage",
                "",
            )
        )
    )

    result["sessionId"] = (
        req.cid
    )

    result["conversationId"] = (
        req.cid
    )

    return result


@app.post("/api/v1/session/clear")
def clear_session(
    user_id: str = "anonymous",
    conversation_id: str = "default",
):
    if (
        not user_id
        or user_id == "anonymous"
    ):
        raise HTTPException(
            status_code=400,
            detail="缺少登入 user_id",
        )

    normalized_conversation_id = (
        normalize_conversation_id(
            conversation_id
        )
    )

    agent = get_agent(
        user_id=user_id,
        conversation_id=
            normalized_conversation_id,
    )

    try:
        agent.memory.clear_thread()

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=(
                "清除 GetZep 對話失敗："
                f"{error}"
            ),
        )

    agent.state.reset()

    return {
        "ok": True,
        "user_id":
            user_id,

        "conversation_id":
            normalized_conversation_id,

        "message":
            "已清除指定的 GetZep 對話",
    }


"""
BLINK AI API 第三段：skin-records CRUD + reports
用法：把本檔內容 append 到 api/api_server.py 尾端（或 import 進去），重啟 uvicorn。
對接：tools/agent/tracking/skin_record_tool.SkinRecordStore（Neo4j）
     tools/agent/tracking/skin_report_tool.build_report / render_report_text
"""
# ══════════ 第三段：skin-records CRUD + reports ══════════
from datetime import date as _Date
from fastapi import HTTPException

from tools.agent.tracking.skin_record_tool import SkinRecordStore
from tools.agent.tracking.skin_save_tool import save_skin_record
from tools.agent.tracking.skin_report_tool import build_report, render_report_text

_store = None

def get_store() -> SkinRecordStore:
    global _store
    if _store is None:
        _store = SkinRecordStore()   # 讀 .env 的 NEO4J_URI/USER/PASSWORD
    return _store


class SkinRecordCreate(BaseModel):
    user_id: str = "anonymous"
    issue: str                      # dryness / acne / redness ...
    zone: str                       # left_cheek / chin / forehead ...
    severity: int                   # 1~5
    note: str = ""
    products: list[str] = []
    duration_days: Optional[int] = None


class SkinRecordPatch(BaseModel):
    user_id: str = "anonymous"
    severity: Optional[int] = None
    note: Optional[str] = None
    issue: Optional[str] = None
    zone: Optional[str] = None


@app.post("/api/skin-records")
def create_skin_record(req: SkinRecordCreate):
    """膚況紀錄表單直存（結構化路徑，不經 TAIDE）
    走 save_skin_record 以套用同學的標準化＋連勝天數計算"""
    if not (1 <= req.severity <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    draft = {
        "intent": "create",
        "issue": req.issue,
        "zone": req.zone,
        "severity": req.severity,
        "note": req.note,
        "products": req.products,
        "duration_days": req.duration_days,
    }
    try:
        result = save_skin_record(get_store(), req.user_id, draft)
        return {"ok": True, **(result or {})}
    except Exception as e:
        raise HTTPException(500, f"存檔失敗：{e}")


@app.get("/api/skin-records")
def list_skin_records(user_id: str = "anonymous",
                      date_from: Optional[str] = None,
                      date_to: Optional[str] = None):
    """歷史紀錄查詢（date_from/date_to 格式 YYYY-MM-DD，可省略）"""
    try:
        records = get_store().query(user_id, date_from=date_from, date_to=date_to)
        return {"ok": True, "count": len(records), "records": records}
    except TypeError:
        # 同學的 query 若沒有 date_to 參數
        records = get_store().query(user_id, date_from=date_from)
        return {"ok": True, "count": len(records), "records": records}
    except Exception as e:
        raise HTTPException(500, f"查詢失敗：{e}")


@app.patch("/api/skin-records/{record_id}")
def patch_skin_record(record_id: str, req: SkinRecordPatch):
    """修改紀錄（只更新有帶的欄位）"""
    fields = {k: v for k, v in req.model_dump().items()
              if k != "user_id" and v is not None}
    if not fields:
        raise HTTPException(400, "沒有要更新的欄位")
    if "severity" in fields and not (1 <= fields["severity"] <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    ok = get_store().update(req.user_id, record_id, fields)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄")
    return {"ok": True, "updated": list(fields.keys())}


@app.delete("/api/skin-records/{record_id}")
def delete_skin_record(record_id: str, user_id: str = "anonymous"):
    ok = get_store().delete(user_id, record_id)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄，可能已被刪除")
    return {"ok": True}


@app.get("/api/skin-reports/current")
def current_skin_report(user_id: str = "anonymous"):
    """最新膚況分析：先查連續天數資格，不足回進度非error（前端畫進度條）"""
    store = get_store()
    try:
        elig = store.check_eligibility(user_id, min_days=5)
    except Exception as e:
        raise HTTPException(500, f"資格查詢失敗：{e}")

    if not elig.get("eligible", False):
        return {
            "ok": True, "eligible": False,
            "streak_days": elig.get("consecutive_days", elig.get("streak_days", 0)),
            "min_days": 5,
            "message": "膚況分析表需要連續 5 天的紀錄才能產出，繼續加油！",
        }

    try:
        report = build_report(store, user_id)          # 簽名若不同見下方 fallback
    except TypeError:
        records = store.query(user_id)
        report = build_report(records)
    try:
        text = render_report_text(report)
    except Exception:
        text = str(report)

    return {"ok": True, "eligible": True,
            "report_text": text,
            "report": report.model_dump() if hasattr(report, "model_dump") else report}


# ══════════ 第三段：skin-records CRUD + reports ══════════
from fastapi import HTTPException

from tools.agent.tracking.skin_record_tool import SkinRecordStore
from tools.agent.tracking.skin_save_tool import save_skin_record
from tools.agent.tracking.skin_report_tool import build_report, render_report_text

_store = None

def get_store() -> SkinRecordStore:
    global _store
    if _store is None:
        _store = SkinRecordStore()
    return _store


class SkinRecordCreate(BaseModel):
    user_id: str = "anonymous"
    issue: str
    zone: str
    severity: int
    note: str = ""
    products: list[str] = []
    duration_days: Optional[int] = None


class SkinRecordPatch(BaseModel):
    user_id: str = "anonymous"
    severity: Optional[int] = None
    note: Optional[str] = None
    issue: Optional[str] = None
    zone: Optional[str] = None


@app.post("/api/skin-records")
def create_skin_record(req: SkinRecordCreate):
    if not (1 <= req.severity <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    draft = {
        "intent": "create", "issue": req.issue, "zone": req.zone,
        "severity": req.severity, "note": req.note,
        "products": req.products, "duration_days": req.duration_days,
    }
    try:
        result = save_skin_record(get_store(), req.user_id, draft)
        return {"ok": True, **(result or {})}
    except Exception as e:
        raise HTTPException(500, f"存檔失敗：{e}")


@app.get("/api/skin-records")
def list_skin_records(user_id: str = "anonymous",
                      date_from: Optional[str] = None,
                      date_to: Optional[str] = None):
    try:
        records = get_store().query(user_id, date_from=date_from, date_to=date_to)
    except TypeError:
        records = get_store().query(user_id, date_from=date_from)
    except Exception as e:
        raise HTTPException(500, f"查詢失敗：{e}")
    return {"ok": True, "count": len(records), "records": records}


@app.patch("/api/skin-records/{record_id}")
def patch_skin_record(record_id: str, req: SkinRecordPatch):
    fields = {k: v for k, v in req.model_dump().items()
              if k != "user_id" and v is not None}
    if not fields:
        raise HTTPException(400, "沒有要更新的欄位")
    if "severity" in fields and not (1 <= fields["severity"] <= 5):
        raise HTTPException(400, "severity 必須是 1~5")
    ok = get_store().update(req.user_id, record_id, fields)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄")
    return {"ok": True, "updated": list(fields.keys())}


@app.delete("/api/skin-records/{record_id}")
def delete_skin_record(record_id: str, user_id: str = "anonymous"):
    ok = get_store().delete(user_id, record_id)
    if not ok:
        raise HTTPException(404, "找不到這筆紀錄，可能已被刪除")
    return {"ok": True}


@app.get("/api/skin-reports/current")
def current_skin_report(user_id: str = "anonymous"):
    store = get_store()
    try:
        elig = store.check_eligibility(user_id, min_days=5)
    except Exception as e:
        raise HTTPException(500, f"資格查詢失敗：{e}")

    if not elig.get("eligible", False):
        return {"ok": True, "eligible": False,
                "streak_days": elig.get("consecutive_days", elig.get("streak_days", 0)),
                "min_days": 5,
                "message": "膚況分析表需要連續 5 天的紀錄才能產出，繼續加油！"}

    try:
        report = build_report(store, user_id)
    except TypeError:
        report = build_report(store.query(user_id))
    try:
        text = render_report_text(report)
    except Exception:
        text = str(report)
    return {"ok": True, "eligible": True, "report_text": text,
            "report": report.model_dump() if hasattr(report, "model_dump") else report}


# ══════════ 前端相容層：skin-records 她的payload / profile / checkin ══════════
from datetime import datetime, timezone

_REGION_TO_ZONE = {"t_zone": "t_zone", "left_cheek": "left_cheek",
                   "right_cheek": "right_cheek", "chin": "chin"}
_CONDITION_TO_ISSUE = {
    "dryness": "dryness", "oiliness": "oiliness", "tightness": "dryness",
    "redness_feeling": "redness", "roughness": "dryness",
    "sticky_feeling": "oiliness", "stable": "stable",
}

class FrontendSkinRecord(BaseModel):
    recordDate: Optional[str] = None
    region: str
    conditions: list[str]
    severity: int
    notes: str = ""
    user_id: Optional[str] = None
    session_id: Optional[str] = None


@app.post("/api/skin-records/frontend")
def create_skin_record_frontend(req: FrontendSkinRecord):
    """前端 SkinRecordPayload 直入口（欄位映射後走同一 save）"""
    uid = req.user_id or req.session_id or "anonymous"
    issue = _CONDITION_TO_ISSUE.get(req.conditions[0], req.conditions[0]) \
            if req.conditions else "stable"
    extra = "、".join(req.conditions[1:]) if len(req.conditions) > 1 else ""
    note = req.notes + (f"（另有：{extra}）" if extra else "")
    draft = {"intent": "create", "issue": issue,
             "zone": _REGION_TO_ZONE.get(req.region, req.region),
             "severity": req.severity, "note": note, "products": []}
    try:
        result = save_skin_record(get_store(), uid, draft)
        return {"ok": True, **(result or {})}
    except Exception as e:
        raise HTTPException(500, f"存檔失敗：{e}")


class ProfileForm(BaseModel):
    name: str = ""
    gender: str = ""
    birthday: str = ""
    email: str = ""
    lineBound: bool = False
    skinType: str = ""
    allergens: list[str] = []
    otherAllergen: str = ""
    customerType: str = ""
    user_id: Optional[str] = None
    session_id: Optional[str] = None

_SKINTYPE_MAP = {"油性肌": "oily", "乾性肌": "dry", "中性肌": "normal",
                 "混合肌": "combination", "敏感肌": "sensitive"}




# ══════════ 每日簽到 / 集點 / 功能解鎖 API ══════════
from zoneinfo import ZoneInfo


CHECKIN_TOTAL_DAYS = 14
CHECKIN_POINTS_PER_DAY = 10

BEAUTY_UNLOCK_DAY = 5
DOCTOR_UNLOCK_DAY = 7

CHECKIN_TIMEZONE_NAME = "Asia/Taipei"
CHECKIN_TIMEZONE = ZoneInfo(CHECKIN_TIMEZONE_NAME)


def _resolve_checkin_uid(
    user_id: str = "anonymous",
    session_id: Optional[str] = None,
) -> str:
    """
    目前相容既有前端：
    - 有 user_id 就使用 user_id
    - 沒有 user_id 但有 session_id 就使用 session_id
    - 都沒有則 anonymous
    """
    if user_id and user_id != "anonymous":
        return user_id

    if session_id:
        return session_id

    return "anonymous"


def _get_checkin_collection():
    """
    沿用目前專案既有的 MongoDB router。
    不新增新的 DB connection。
    """
    from database.cosmetic_db_router import db_router as db

    return db["daily_checkins"]


def _get_checkin_time():
    """
    回傳：
    1. UTC 時間：方便資料庫統一排序
    2. 台灣時間：每日簽到日期判斷

    非常重要：
    每日是否已簽到要使用 Asia/Taipei，
    不能直接拿 UTC 日期。
    """
    now_utc = datetime.now(timezone.utc)

    now_taipei = now_utc.astimezone(
        CHECKIN_TIMEZONE
    )

    return now_utc, now_taipei


def _get_user_checkin_records(
    user_id: str,
):
    """
    取得某位使用者所有簽到紀錄。

    舊資料只有：
    - user_id
    - date
    - created_at

    新資料則會再有：
    - checked_in_at
    - timezone
    - points_earned
    - cycle_number
    - day_number

    因此這裡同時相容舊資料。
    """
    col = _get_checkin_collection()

    records = list(
        col.find(
            {
                "user_id": user_id,
            },
            {
                "_id": 0,
            },
        ).sort(
            [
                ("date", 1),
                ("created_at", 1),
            ]
        )
    )

    return records


def _build_checkin_status(
    user_id: str,
):
    """
    根據 MongoDB 所有簽到紀錄，
    建立前端每日簽到頁需要的完整狀態。

    規則：
    - 14 天一輪
    - 一個台灣日期只能簽一次
    - 每次 +10P
    - Day 14 完成當天維持 14/14
    - 下一個日期才進下一輪
    - 總點數不重置
    - Day 5 美妝小知識永久解鎖
    - Day 7 皮膚科建議永久解鎖
    """
    records = _get_user_checkin_records(
        user_id
    )

    _, now_taipei = _get_checkin_time()

    today = now_taipei.strftime(
        "%Y-%m-%d"
    )

    total_count = len(records)

    total_points = sum(
        int(
            record.get(
                "points_earned",
                CHECKIN_POINTS_PER_DAY,
            )
        )
        for record in records
    )

    today_checked_in = any(
        str(
            record.get(
                "date",
                "",
            )
        )
        == today
        for record in records
    )

    full_cycles = (
        total_count
        // CHECKIN_TOTAL_DAYS
    )

    remainder = (
        total_count
        % CHECKIN_TOTAL_DAYS
    )

    current_cycle = 1
    current_cycle_records = []
    cycle_completed = False

    # -----------------------------------------------------
    # 完全沒有任何簽到
    # -----------------------------------------------------

    if total_count == 0:
        current_cycle = 1

        current_cycle_records = []

        cycle_completed = False

    # -----------------------------------------------------
    # 剛好是 14、28、42... 筆
    # -----------------------------------------------------

    elif remainder == 0:

        last_record = records[-1]

        last_date = str(
            last_record.get(
                "date",
                "",
            )
        )

        if last_date >= today:
            current_cycle = max(
                full_cycles,
                1,
            )

            current_cycle_records = (
                records[
                    -CHECKIN_TOTAL_DAYS:
                ]
            )

            cycle_completed = True

        else:
            current_cycle = (
                full_cycles + 1
            )

            current_cycle_records = []

            cycle_completed = False

    # -----------------------------------------------------
    # 本輪還沒做到 Day 14
    # -----------------------------------------------------

    else:
        current_cycle = (
            full_cycles + 1
        )

        current_cycle_records = (
            records[-remainder:]
        )

        cycle_completed = False

    completed_count = len(
        current_cycle_records
    )

    completed_days = list(
        range(
            1,
            completed_count + 1,
        )
    )

    if completed_count >= CHECKIN_TOTAL_DAYS:
        next_day = None

    else:
        next_day = (
            completed_count + 1
        )

    beauty_unlocked = (
        total_count
        >= BEAUTY_UNLOCK_DAY
    )

    doctor_unlocked = (
        total_count
        >= DOCTOR_UNLOCK_DAY
    )

    beauty_remaining = (
        0
        if beauty_unlocked
        else max(
            BEAUTY_UNLOCK_DAY
            - total_count,
            0,
        )
    )

    doctor_remaining = (
        0
        if doctor_unlocked
        else max(
            DOCTOR_UNLOCK_DAY
            - total_count,
            0,
        )
    )

    # -----------------------------------------------------
    # 回傳當輪每一天的日期與時間
    # -----------------------------------------------------

    current_cycle_checkins = []

    for index, record in enumerate(
        current_cycle_records,
        start=1,
    ):
        checked_in_at = (
            record.get(
                "checked_in_at"
            )
            or record.get(
                "created_at"
            )
        )

        current_cycle_checkins.append(
            {
                "day_number": index,

                "date":
                    record.get(
                        "date"
                    ),

                "checked_in_at":
                    checked_in_at,

                "points_earned":
                    int(
                        record.get(
                            "points_earned",
                            CHECKIN_POINTS_PER_DAY,
                        )
                    ),
            }
        )

    last_checkin_at = None

    if records:
        last_record = records[-1]

        last_checkin_at = (
            last_record.get(
                "checked_in_at"
            )
            or last_record.get(
                "created_at"
            )
        )

    can_check_in = (
        not today_checked_in
        and not cycle_completed
    )

    return {
        "ok": True,

        "user_id":
            user_id,

        "timezone":
            CHECKIN_TIMEZONE_NAME,

        "today":
            today,

        "points":
            total_points,

        "total_checkins":
            total_count,

        "current_cycle":
            current_cycle,

        "completed_days":
            completed_days,

        "completed_count":
            completed_count,

        "current_cycle_checkins":
            current_cycle_checkins,

        "today_checked_in":
            today_checked_in,

        "can_check_in":
            can_check_in,

        "cycle_completed":
            cycle_completed,

        "next_day":
            next_day,

        "beauty_unlocked":
            beauty_unlocked,

        "doctor_unlocked":
            doctor_unlocked,

        "beauty_remaining":
            beauty_remaining,

        "doctor_remaining":
            doctor_remaining,

        "last_checkin_at":
            last_checkin_at,
    }


# =========================================================
# GET：取得目前簽到頁狀態
# =========================================================

@app.get("/api/checkin/status")
def get_daily_checkin_status(
    user_id: str = "anonymous",
    session_id: Optional[str] = None,
):
    """
    前端一進入 /daily-checkin 時呼叫。

    回傳：
    - 點數
    - 現在第幾輪
    - 本輪完成幾天
    - 今日是否已簽
    - Day 5 / Day 7 是否解鎖
    """
    uid = _resolve_checkin_uid(
        user_id,
        session_id,
    )

    try:
        return _build_checkin_status(
            uid
        )

    except Exception as e:
        raise HTTPException(
            500,
            f"取得簽到狀態失敗：{e}",
        )


# =========================================================
# POST：今日簽到
# =========================================================

@app.post("/api/checkin")
def daily_checkin(
    user_id: str = "anonymous",
    session_id: Optional[str] = None,
):
    """
    每日簽到。

    後端負責：
    - 判斷台灣今天日期
    - 防止同日重複簽到
    - 計算 Day 1 ~ Day 14
    - +10P
    - 記錄真正簽到時間
    - 判斷功能解鎖
    """
    uid = _resolve_checkin_uid(
        user_id,
        session_id,
    )

    try:
        before_status = (
            _build_checkin_status(
                uid
            )
        )

        # -------------------------------------------------
        # 今天已經簽過
        # -------------------------------------------------

        if before_status[
            "today_checked_in"
        ]:
            return {
                "ok": True,

                "already": True,

                "message":
                    "今天已經簽到過囉，明天再回來累積下一天 ♡",

                "checkin": None,

                "status":
                    before_status,
            }

        # -------------------------------------------------
        # Day 14 當天已完成
        # 理論上 today_checked_in 已經會擋住，
        # 這裡多一層保護。
        # -------------------------------------------------

        if not before_status[
            "can_check_in"
        ]:
            return {
                "ok": True,

                "already": True,

                "message":
                    f"第 {before_status['current_cycle']} 輪已完成 ♡ 明天會自動開始下一輪。",

                "checkin": None,

                "status":
                    before_status,
            }

        next_day = (
            before_status[
                "next_day"
            ]
            or 1
        )

        cycle_number = (
            before_status[
                "current_cycle"
            ]
        )

        now_utc, now_taipei = (
            _get_checkin_time()
        )

        today = (
            now_taipei.strftime(
                "%Y-%m-%d"
            )
        )

        checkin_document = {
            "user_id":
                uid,

            # 台灣日期
            "date":
                today,

            # UTC，保留統一的系統時間
            "created_at":
                now_utc.isoformat(),

            # 使用者看到的台灣簽到時間
            "checked_in_at":
                now_taipei.isoformat(),

            "timezone":
                CHECKIN_TIMEZONE_NAME,

            "points_earned":
                CHECKIN_POINTS_PER_DAY,

            "cycle_number":
                cycle_number,

            "day_number":
                next_day,
        }

        col = _get_checkin_collection()

        # 再檢查一次，
        # 避免同一時間重複按鈕造成兩筆。
        existing = col.find_one(
            {
                "user_id":
                    uid,

                "date":
                    today,
            }
        )

        if existing:
            status = (
                _build_checkin_status(
                    uid
                )
            )

            return {
                "ok": True,

                "already": True,

                "message":
                    "今天已經簽到過囉，明天再回來累積下一天 ♡",

                "checkin": None,

                "status":
                    status,
            }

        col.insert_one(
            checkin_document
        )

        after_status = (
            _build_checkin_status(
                uid
            )
        )

        beauty_just_unlocked = (
            not before_status[
                "beauty_unlocked"
            ]
            and after_status[
                "beauty_unlocked"
            ]
        )

        doctor_just_unlocked = (
            not before_status[
                "doctor_unlocked"
            ]
            and after_status[
                "doctor_unlocked"
            ]
        )

        if next_day == CHECKIN_TOTAL_DAYS:
            message = (
                f"✦ 第 {next_day} 天簽到成功，"
                f"獲得 {CHECKIN_POINTS_PER_DAY}P ♡"
            )

        elif doctor_just_unlocked:
            message = (
                f"✦ 第 {next_day} 天簽到成功，"
                f"獲得 {CHECKIN_POINTS_PER_DAY}P，"
                "皮膚科建議已解鎖！"
            )

        elif beauty_just_unlocked:
            message = (
                f"✦ 第 {next_day} 天簽到成功，"
                f"獲得 {CHECKIN_POINTS_PER_DAY}P，"
                "每日美妝小知識已解鎖！"
            )

        else:
            message = (
                f"✦ 第 {next_day} 天簽到成功，"
                f"獲得 {CHECKIN_POINTS_PER_DAY}P ♡"
            )

        checkin_result = {
            key: value
            for key, value
            in checkin_document.items()
            if key != "_id"
        }

        return {
            "ok": True,

            "already":
                False,

            "message":
                message,

            "checkin":
                checkin_result,

            "status":
                after_status,
        }

    except Exception as e:
        raise HTTPException(
            500,
            f"簽到失敗：{e}",
        )


# =========================================================
# GET：查看所有簽到歷史
# =========================================================

@app.get("/api/checkin/history")
def get_daily_checkin_history(
    user_id: str = "anonymous",
    session_id: Optional[str] = None,
):
    """
    查詢使用者所有簽到時間。

    目前頁面不一定會顯示，
    但後端已完整保留紀錄，
    之後做歷史頁可以直接使用。
    """
    uid = _resolve_checkin_uid(
        user_id,
        session_id,
    )

    try:
        records = (
            _get_user_checkin_records(
                uid
            )
        )

        history = []

        for index, record in enumerate(
            records
        ):
            cycle_number = (
                index
                // CHECKIN_TOTAL_DAYS
            ) + 1

            day_number = (
                index
                % CHECKIN_TOTAL_DAYS
            ) + 1

            history.append(
                {
                    "cycle_number":
                        cycle_number,

                    "day_number":
                        day_number,

                    "date":
                        record.get(
                            "date"
                        ),

                    "checked_in_at":
                        (
                            record.get(
                                "checked_in_at"
                            )
                            or record.get(
                                "created_at"
                            )
                        ),

                    "timezone":
                        record.get(
                            "timezone",
                            CHECKIN_TIMEZONE_NAME,
                        ),

                    "points_earned":
                        int(
                            record.get(
                                "points_earned",
                                CHECKIN_POINTS_PER_DAY,
                            )
                        ),
                }
            )

        history.reverse()

        return {
            "ok": True,

            "user_id":
                uid,

            "count":
                len(history),

            "history":
                history,
        }

    except Exception as e:
        raise HTTPException(
            500,
            f"取得簽到歷史失敗：{e}",
        )
from api.profile_api import (
    create_profile_router,
 )

app.include_router(
    create_profile_router(get_agent)
)

class QuizSubmitRequest(BaseModel):
    user_id: str
    selected_answers: Dict[str, str]
    session_id: Optional[str] = None
    message_id: Optional[str] = None

@app.get("/api/quiz/questions")
def get_customer_quiz_questions():
    """
    提供消費人格 Quiz 題目給前端。
    """

    questions = get_quiz_questions()

    return {
        "ok": True,
        "questions": questions,
    }


@app.post("/api/quiz/submit")
def submit_customer_quiz(
    payload: QuizSubmitRequest
):
    """
    接收完整 Quiz 答案，
    產生 Quiz 分析結果，
    並寫入：

    1. user_behavior_events
    2. user_quiz_results
    """

    result = record_quiz_result(
        user_id=payload.user_id,
        selected_answers=payload.selected_answers,
        session_id=payload.session_id,
        message_id=payload.message_id,
    )

    return result

@app.get("/api/quiz/latest")
def get_customer_latest_quiz(
    user_id: str
):
    """
    取得使用者最新一次消費人格測驗結果。

    如果從未測驗：
    has_completed = False
    """

    try:
        return get_latest_quiz_result(
            user_id=user_id
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                "取得 Quiz 結果失敗："
                f"{error}"
            ),
        )
