BEGIN;

CREATE TABLE IF NOT EXISTS taiwan_local_terms (
    id BIGSERIAL PRIMARY KEY,
    dataset TEXT NOT NULL CHECK (dataset IN ('beauty_slang', 'facial_drug_alias')),
    dataset_item_id INTEGER NOT NULL CHECK (dataset_item_id > 0),
    term TEXT NOT NULL,
    normalized_term TEXT NOT NULL,
    category TEXT NOT NULL,
    canonical TEXT,
    meaning TEXT,
    handling TEXT,
    risk TEXT CHECK (risk IS NULL OR risk IN ('low', 'moderate', 'high')),
    action TEXT,
    note TEXT NOT NULL DEFAULT '',
    version DATE NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dataset, dataset_item_id, version),
    UNIQUE (dataset, normalized_term, version)
);

CREATE INDEX IF NOT EXISTS idx_taiwan_local_terms_lookup
    ON taiwan_local_terms (normalized_term)
    WHERE active = TRUE;

CREATE INDEX IF NOT EXISTS idx_taiwan_local_terms_dataset_active
    ON taiwan_local_terms (dataset, active);

CREATE INDEX IF NOT EXISTS idx_taiwan_local_terms_payload_gin
    ON taiwan_local_terms USING GIN (payload);

CREATE TABLE IF NOT EXISTS taiwan_lexicon_sources (
    id BIGSERIAL PRIMARY KEY,
    dataset TEXT NOT NULL CHECK (dataset IN ('beauty_slang', 'facial_drug_alias')),
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    version DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dataset, url, version)
);

COMMENT ON TABLE taiwan_local_terms IS
    'Curated Taiwan beauty slang and facial medicine aliases; lexicon only, not medical advice.';

COMMENT ON COLUMN taiwan_local_terms.payload IS
    'Original reviewed JSON entry retained for forward-compatible fields and auditability.';

COMMIT;
