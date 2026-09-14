BEGIN;

ALTER TABLE auth_sessions DROP COLUMN IF EXISTS auth_method;

COMMIT;

