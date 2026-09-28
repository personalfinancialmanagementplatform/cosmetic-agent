BEGIN;

CREATE TABLE IF NOT EXISTS user_behavior_events (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL DEFAULT 'default',
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_behavior_events_user_time
    ON user_behavior_events (user_id, occurred_at DESC);

CREATE INDEX IF NOT EXISTS idx_user_behavior_events_type_time
    ON user_behavior_events (event_type, occurred_at DESC);

CREATE TABLE IF NOT EXISTS user_analysis_profiles (
    user_id TEXT PRIMARY KEY,
    profile JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_event_count INTEGER NOT NULL DEFAULT 0,
    analyzed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE user_behavior_events IS
    'PostgreSQL replacement for the legacy MongoDB user_behavior_events collection.';

COMMENT ON TABLE user_analysis_profiles IS
    'Deterministic personalization summary derived from PostgreSQL profile, quiz, preference, and behavior data.';

COMMIT;
