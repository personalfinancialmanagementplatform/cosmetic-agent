from scripts.verify_staging_isolation import validate_staging_environment


def staging_env() -> dict[str, str]:
    return {
        "APP_ENV": "staging",
        "APP_RELEASE": "staging-abc123",
        "STAGING_CONFIRM_ISOLATED_DATA": "1",
        "STAGING_HOST": "127.0.0.1",
        "STAGING_PORT": "18110",
        "DATABASE_URL": "postgresql://stage_role:stage@db.local/blink_staging",
        "REDIS_URL": "redis://127.0.0.1:6389/0",
        "ZEP_API_KEY": "stage-zep",
        "NEO4J_URI": "neo4j://stage-neo4j.local:7687",
        "NEO4J_USER": "stage-user",
        "NEO4J_PASSWORD": "stage-password",
        "CHAT_GUEST_SESSION_SECRET": "stage-guest-secret",
        "METRICS_BEARER_TOKEN": "stage-metrics-token",
        "CHAT_ADMISSION_REQUIRE_REDIS": "1",
        "CHAT_JOB_STORE_REQUIRE_REDIS": "1",
        "APP_RELEASE_REQUIRED": "1",
        "METRICS_ALLOW_LOOPBACK": "0",
    }


def production_env() -> dict[str, str]:
    return {
        "APP_RELEASE": "production-current",
        "DATABASE_URL": "postgresql://prod_role:prod@db.local/blink",
        "REDIS_URL": "redis://127.0.0.1:6379/0",
        "ZEP_API_KEY": "prod-zep",
        "NEO4J_URI": "neo4j://prod-neo4j.local:7687",
        "NEO4J_USER": "prod-user",
        "NEO4J_PASSWORD": "prod-password",
        "CHAT_GUEST_SESSION_SECRET": "prod-guest-secret",
    }


def test_isolated_staging_environment_passes():
    assert validate_staging_environment(staging_env(), production_env()) == []


def test_production_database_is_rejected_even_with_another_password():
    env = staging_env()
    env["DATABASE_URL"] = "postgresql://prod_role:another@db.local/blink"
    errors = validate_staging_environment(env, production_env())
    assert "DATABASE_URL targets the production database" in errors


def test_production_state_credentials_are_rejected():
    env = staging_env()
    env["ZEP_API_KEY"] = "prod-zep"
    env["NEO4J_URI"] = "neo4j://prod-neo4j.local:7687"
    errors = validate_staging_environment(env, production_env())
    assert "ZEP_API_KEY matches production" in errors
    assert "NEO4J_URI matches production" in errors


def test_public_bind_production_port_and_fallback_are_rejected():
    env = staging_env()
    env.update({
        "STAGING_HOST": "0.0.0.0",
        "STAGING_PORT": "8010",
        "CHAT_JOB_STORE_REQUIRE_REDIS": "0",
    })
    errors = validate_staging_environment(env, production_env())
    assert "STAGING_HOST must be loopback" in errors
    assert "STAGING_PORT collides with a managed production port" in errors
    assert "CHAT_JOB_STORE_REQUIRE_REDIS must equal 1" in errors


def test_oauth_requires_staging_callbacks_cookie_names_and_origins():
    env = staging_env()
    env["STAGING_REQUIRE_OAUTH"] = "1"
    env.update({
        "GOOGLE_CLIENT_ID": "stage-google",
        "GOOGLE_CLIENT_SECRET": "stage-google-secret",
        "GOOGLE_CALLBACK_URL": "https://api.blinkai.tw/api/auth/google/callback",
        "LINE_CHANNEL_ID": "stage-line",
        "LINE_CHANNEL_SECRET": "stage-line-secret",
        "LINE_CALLBACK_URL": "https://staging-api.blinkai.tw/api/auth/line/callback",
        "OAUTH_ONBOARDING_SECRET": "stage-onboarding",
        "AUTH_SESSION_COOKIE_NAME": "blink_session",
        "OAUTH_ONBOARDING_COOKIE_NAME": "blink_stage_oauth_onboarding",
        "OAUTH_LINK_COOKIE_NAME": "blink_stage_oauth_link",
        "CHAT_GUEST_COOKIE_NAME": "blink_stage_guest",
        "CORS_ALLOW_ORIGINS": "https://blinkai.tw,*",
        "SESSION_TRUSTED_ORIGINS": "https://staging.blinkai.tw",
    })
    errors = validate_staging_environment(env, production_env())
    assert "GOOGLE_CALLBACK_URL must use https://staging-api.blinkai.tw" in errors
    assert "AUTH_SESSION_COOKIE_NAME must be staging-specific" in errors
    assert "CORS_ALLOW_ORIGINS cannot contain wildcard" in errors
    assert "CORS_ALLOW_ORIGINS cannot include production frontend origins" in errors
