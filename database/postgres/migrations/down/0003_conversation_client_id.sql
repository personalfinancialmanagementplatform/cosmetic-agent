BEGIN;

DROP INDEX IF EXISTS uq_conversations_user_client_id;
ALTER TABLE conversations DROP COLUMN IF EXISTS client_conversation_id;

COMMIT;

