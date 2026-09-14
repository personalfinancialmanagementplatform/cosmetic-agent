BEGIN;

ALTER TABLE conversations
    ADD COLUMN IF NOT EXISTS client_conversation_id TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS uq_conversations_user_client_id
    ON conversations (user_id, client_conversation_id)
    WHERE client_conversation_id IS NOT NULL;

COMMIT;
