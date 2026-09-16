BEGIN;

CREATE TABLE daily_contents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    content_type TEXT NOT NULL
        CHECK (content_type IN ('beauty_tip', 'dermatologist_faq')),
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT 'manual'
        CHECK (source_kind IN ('manual', 'neo4j_import', 'crawler', 'rss', 'api')),
    source_name TEXT,
    source_url TEXT,
    source_published_at TIMESTAMPTZ,
    review_status TEXT NOT NULL DEFAULT 'pending_review'
        CHECK (review_status IN ('pending_review', 'published', 'rejected', 'archived')),
    reviewer_notes TEXT,
    reviewed_at TIMESTAMPTZ,
    published_at TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    display_priority INTEGER NOT NULL DEFAULT 0,
    content_hash TEXT NOT NULL UNIQUE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (char_length(btrim(title)) > 0),
    CHECK (char_length(btrim(summary)) > 0),
    CHECK (source_url IS NULL OR source_url ~ '^https?://'),
    CHECK (
        review_status <> 'published'
        OR (is_active = TRUE AND reviewed_at IS NOT NULL AND published_at IS NOT NULL)
    )
);

CREATE INDEX ix_daily_contents_publication
    ON daily_contents (content_type, display_priority DESC, published_at DESC)
    WHERE review_status = 'published' AND is_active = TRUE;

CREATE INDEX ix_daily_contents_review_queue
    ON daily_contents (review_status, created_at DESC);

INSERT INTO daily_contents (
    content_type,
    title,
    summary,
    source_kind,
    review_status,
    reviewer_notes,
    reviewed_at,
    published_at,
    is_active,
    display_priority,
    content_hash
) VALUES
(
    'beauty_tip',
    '保養不是步驟越多越好，而是越適合自己越好。',
    '從清潔、保濕與防曬開始，建立能長期維持的基礎習慣。',
    'manual',
    'published',
    '由既有每日簽到頁固定文案移入。',
    now(),
    now(),
    TRUE,
    100,
    encode(digest('beauty_tip|保養不是步驟越多越好，而是越適合自己越好。', 'sha256'), 'hex')
),
(
    'dermatologist_faq',
    '最近有肌膚問題嗎？先記錄症狀與持續時間。',
    '點擊後可進入膚況諮詢，整理部位、程度與目前使用產品。',
    'manual',
    'published',
    '由既有每日簽到頁固定文案移入；非個別醫療診斷。',
    now(),
    now(),
    TRUE,
    100,
    encode(digest('dermatologist_faq|最近有肌膚問題嗎？先記錄症狀與持續時間。', 'sha256'), 'hex')
)
ON CONFLICT (content_hash) DO NOTHING;

COMMIT;
