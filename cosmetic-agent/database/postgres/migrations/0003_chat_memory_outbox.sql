-- Additive rollout: legacy Zep history is seeded only when a conversation next writes.
-- No old mirror rows are deleted or treated as a complete history.
CREATE TABLE IF NOT EXISTS chat_memory_state (
    conversation_id uuid PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    history jsonb NOT NULL DEFAULT '[]',
    profile jsonb NOT NULL DEFAULT '{}',
    index_entry jsonb NOT NULL DEFAULT '{}',
    sync_paused boolean NOT NULL DEFAULT false,
    sync_pause_until timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS zep_sync_outbox (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    event_key text NOT NULL UNIQUE,
    payload jsonb NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'processing', 'sent', 'dead')),
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    lease_token uuid,
    lease_until timestamptz,
    last_error_type text,
    created_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz
);
CREATE INDEX IF NOT EXISTS zep_sync_outbox_ready ON zep_sync_outbox(status, available_at, id);
CREATE INDEX IF NOT EXISTS zep_sync_outbox_conversation ON zep_sync_outbox(conversation_id, id);
