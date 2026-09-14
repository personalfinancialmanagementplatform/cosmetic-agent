BEGIN;

ALTER TABLE auth_sessions
    ADD COLUMN IF NOT EXISTS auth_method TEXT NOT NULL DEFAULT 'password';

COMMIT;
