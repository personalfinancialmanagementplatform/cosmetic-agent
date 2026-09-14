"""Verified-email registration endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from database.repositories.email_registration import (
    EmailRegistrationError,
    EmailRegistrationRateLimitedError,
    InvalidEmailRegistrationCodeError,
)
from database.repositories.password_auth import (
    EmailUnavailableError,
    PasswordAuthValidationError,
    UsernameUnavailableError,
)


router = APIRouter(prefix="/api/auth/password/register", tags=["auth"])


class RegistrationCodeRequest(BaseModel):
    email: str


class RegistrationConfirmRequest(BaseModel):
    request_id: UUID
    email: str
    code: str
    username: str
    password: str


def register_email_registration_routes(
    *,
    service_factory: Callable[[], Any],
    issue_auth_session: Callable[..., Any],
) -> None:
    @router.post("/request")
    def request_registration_code(req: RegistrationCodeRequest) -> dict[str, Any]:
        try:
            dispatch = service_factory().request_code(email=req.email)
        except PasswordAuthValidationError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except EmailUnavailableError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except EmailRegistrationRateLimitedError as error:
            raise HTTPException(status_code=429, detail=str(error)) from error
        except EmailRegistrationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except Exception as error:
            raise HTTPException(status_code=502, detail="驗證信寄送失敗") from error
        return {
            "ok": True,
            "request_id": str(dispatch.challenge_id),
            "expires_in_seconds": dispatch.expires_in_seconds,
        }

    @router.post("/confirm")
    def confirm_registration(
        req: RegistrationConfirmRequest,
        request: Request,
        response: Response,
    ) -> dict[str, Any]:
        try:
            account = service_factory().confirm(
                request_id=req.request_id,
                email=req.email,
                code=req.code,
                username=req.username,
                password=req.password,
            )
        except (PasswordAuthValidationError, InvalidEmailRegistrationCodeError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except (EmailUnavailableError, UsernameUnavailableError) as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except EmailRegistrationError as error:
            raise HTTPException(status_code=500, detail=str(error)) from error

        issue_auth_session(
            request=request,
            response=response,
            user_id=str(account.user_id),
            auth_method="password",
        )
        return {
            "ok": True,
            "user_id": str(account.user_id),
            "username": account.username,
        }
