import pytest

from tools.auth.password_login import (
    LoginAttemptLimiter,
    LoginRateLimitedError,
    PasswordValidationError,
    UsernameValidationError,
    build_default_username_base,
    hash_password,
    normalize_username,
    validate_password,
    validate_username,
    verify_password,
)


def test_normalize_username_accepts_ig_style_prefix():
    assert normalize_username("  @Selina.60523  ") == "selina.60523"


@pytest.mark.parametrize(
    "username",
    ["abc", "name-with-dash", ".selina", "selina.", "selina..qiao", "admin"],
)
def test_invalid_usernames_are_rejected(username):
    with pytest.raises(UsernameValidationError):
        validate_username(username)


def test_valid_username_is_normalized():
    assert validate_username("Selina_60523") == "selina_60523"


def test_default_username_prefers_email_prefix():
    assert build_default_username_base(email="Mike.777@gmail.com") == "mike.777"


def test_default_username_has_safe_fallback_for_non_ascii_name():
    assert build_default_username_base(display_name="莊紫喬") == "blink"


def test_default_username_avoids_reserved_names():
    assert build_default_username_base(email="admin@example.com") == "blink.admin"


@pytest.mark.parametrize("password", ["short1", "onlyletters", "12345678"])
def test_weak_passwords_are_rejected(password):
    with pytest.raises(PasswordValidationError):
        validate_password(password)


def test_password_hash_never_contains_plaintext_and_uses_random_salt():
    password = "member-password-123"
    first = hash_password(password)
    second = hash_password(password)

    assert password not in first
    assert first != second
    assert verify_password(password, first)
    assert not verify_password("wrong-password-123", first)


def test_login_attempt_limiter_blocks_after_five_failures():
    limiter = LoginAttemptLimiter(max_attempts=5, window_seconds=600)
    for _ in range(5):
        limiter.ensure_allowed("client:user")
        limiter.record_failure("client:user")

    with pytest.raises(LoginRateLimitedError):
        limiter.ensure_allowed("client:user")

    limiter.clear("client:user")
    limiter.ensure_allowed("client:user")
