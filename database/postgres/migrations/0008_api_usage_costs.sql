-- BLINK unified API/tool usage ledger and configurable pricing.
CREATE TABLE IF NOT EXISTS api_usage_events (
    id BIGSERIAL PRIMARY KEY,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    category TEXT NOT NULL CHECK (category IN ('ai_model','memory','crawler','other')),
    provider TEXT NOT NULL,
    service TEXT NOT NULL DEFAULT '',
    operation TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'success',
    request_id TEXT,
    input_tokens BIGINT NOT NULL DEFAULT 0,
    cached_input_tokens BIGINT NOT NULL DEFAULT 0,
    output_tokens BIGINT NOT NULL DEFAULT 0,
    total_tokens BIGINT NOT NULL DEFAULT 0,
    quantity NUMERIC(20,6) NOT NULL DEFAULT 1,
    unit_type TEXT NOT NULL DEFAULT 'operation',
    latency_ms NUMERIC(20,3),
    error_type TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_api_usage_occurred ON api_usage_events (occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_api_usage_category ON api_usage_events (category, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_api_usage_provider ON api_usage_events (provider, service, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_api_usage_request ON api_usage_events (request_id) WHERE request_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS api_usage_pricing (
    id BIGSERIAL PRIMARY KEY,
    category TEXT NOT NULL CHECK (category IN ('ai_model','memory','crawler','other')),
    provider TEXT NOT NULL,
    service_pattern TEXT NOT NULL DEFAULT '*',
    operation_pattern TEXT NOT NULL DEFAULT '*',
    currency TEXT NOT NULL DEFAULT 'USD',
    input_usd_per_million NUMERIC(20,8),
    cached_input_usd_per_million NUMERIC(20,8),
    output_usd_per_million NUMERIC(20,8),
    usd_per_unit NUMERIC(20,8),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    effective_from TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_api_usage_pricing_active
ON api_usage_pricing(category, provider, service_pattern, operation_pattern)
WHERE active = TRUE;
