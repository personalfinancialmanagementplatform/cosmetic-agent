"""Storage-independent member username/password authentication contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


class PasswordAuthError(RuntimeError):
    """Base exception for member password authentication."""


class PasswordAuthValidationError(PasswordAuthError):
    """Raised when a username, email, or password is malformed."""


class UsernameUnavailableError(PasswordAuthError):
    """Raised when a username is already owned by another user."""


class EmailUnavailableError(PasswordAuthError):
    """Raised when a verified email is already owned by another user."""


class InvalidCredentialsError(PasswordAuthError):
    """Raised for an unknown username or incorrect password."""


class AccountLockedError(PasswordAuthError):
    """Raised while password login is temporarily locked."""


class PasswordAlreadySetError(PasswordAuthError):
    """Raised when initial password setup is attempted twice."""


class PasswordNotSetError(PasswordAuthError):
    """Raised when password login is not enabled for an account."""


@dataclass(frozen=True, slots=True)
class PasswordAccount:
    user_id: UUID
    username: str
    account_status: str
    password_enabled: bool


class PasswordAuthRepository(Protocol):
    def register(
        self,
        *,
        username: str,
        verified_email: str,
        password: str,
    ) -> PasswordAccount:
        """Create an active local account with a verified unique email."""

    def authenticate(self, *, username: str, password: str) -> PasswordAccount:
        """Validate credentials and update persistent failed-attempt state."""

    def set_initial_password(self, *, user_id: UUID, new_password: str) -> None:
        """Enable password login for an OAuth-created account."""

    def change_password(
        self,
        *,
        user_id: UUID,
        current_password: str,
        new_password: str,
    ) -> None:
        """Replace an existing password after validating the current password."""
