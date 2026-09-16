"""Authentication request schemas."""

from pydantic import BaseModel


class PasswordLoginRequest(BaseModel):
    username: str
    password: str


class PasswordRegisterRequest(BaseModel):
    username: str
    password: str


class UsernameClaimRequest(BaseModel):
    username: str


class ChangeUsernameRequest(BaseModel):
    username: str


class SetPasswordRequest(BaseModel):
    new_password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class VerifyPasswordRequest(BaseModel):
    current_password: str


class ConfirmPasswordResetRequest(BaseModel):
    challenge_id: str
    code: str
    new_password: str
