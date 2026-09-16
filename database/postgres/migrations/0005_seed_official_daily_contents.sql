BEGIN;

-- Curated and paraphrased from official consumer-health sources.
-- These cards provide general education only and are not individual diagnoses.
INSERT INTO daily_contents (
    content_type,
    title,
    summary,
    source_kind,
    source_name,
    source_url,
    review_status,
    reviewer_notes,
    reviewed_at,
    published_at,
    is_active,
    display_priority,
    content_hash,
    metadata
) VALUES
(
    'beauty_tip',
    '洗臉不用追求「洗到很澀」。',
    '使用溫水、溫和清潔品與指腹輕洗即可；毛巾或刷具用力摩擦反而可能刺激肌膚。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-basics/care/face-washing-101',
    'published', '依 AAD 官方衛教改寫；一般保養知識，非個別診斷。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|洗臉不用追求「洗到很澀」。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"cleansing","curation":"official-source-paraphrase"}'::jsonb
),
(
    'beauty_tip',
    '保濕的好時機，是肌膚還微微濕潤時。',
    '洗臉或洗澡後輕拍至微濕再擦保濕品，有助於把水分留在肌膚中。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-basics/dry/dermatologists-tips-relieve-dry-skin',
    'published', '依 AAD 官方衛教改寫；一般保養知識，非個別診斷。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|保濕的好時機，是肌膚還微微濕潤時。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"moisturizing","curation":"official-source-paraphrase"}'::jsonb
),
(
    'beauty_tip',
    '「無香味」不一定等於「無香料」。',
    '標示無香味的產品仍可能含有掩蓋氣味的成分；乾燥或敏感肌可優先留意 fragrance-free 標示。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-basics/dry/dermatologists-tips-relieve-dry-skin',
    'published', '依 AAD 官方衛教改寫；不同地區標示規範可能不同。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|「無香味」不一定等於「無香料」。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"label-reading","curation":"official-source-paraphrase"}'::jsonb
),
(
    'beauty_tip',
    '有效保養不一定需要很多瓶。',
    '先把溫和清潔、適合膚質的保濕與日間防曬做好，再依需要逐步增加產品。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-basics/care/skin-care-budget',
    'published', '依 AAD 官方衛教改寫；一般保養知識，非個別診斷。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|有效保養不一定需要很多瓶。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"routine","curation":"official-source-paraphrase"}'::jsonb
),
(
    'beauty_tip',
    '化妝品開封日，比記憶更可靠。',
    '在包裝上記下開封日期，並留意異味、變色、分層或質地改變；高溫與潮濕會加速產品劣化。',
    'manual', 'U.S. Food and Drug Administration',
    'https://www.fda.gov/cosmetics/cosmetics-labeling-claims/shelf-life-and-expiration-dating-cosmetics',
    'published', '依 FDA 官方消費者資訊改寫。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|化妝品開封日，比記憶更可靠。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"cosmetic-storage","curation":"official-source-paraphrase"}'::jsonb
),
(
    'beauty_tip',
    '眼妝和刷具，不適合與別人共用。',
    '共用可能交換微生物；睫毛膏乾掉也不要加水或口水稀釋，以免增加污染風險。',
    'manual', 'U.S. Food and Drug Administration',
    'https://www.fda.gov/cosmetics/cosmetic-products/eye-cosmetic-safety',
    'published', '依 FDA 官方消費者資訊改寫。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|眼妝和刷具，不適合與別人共用。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"eye-cosmetics","curation":"official-source-paraphrase"}'::jsonb
),
(
    'beauty_tip',
    '「低敏」或「天然」都不是零過敏保證。',
    '成分來源不等於安全程度；第一次使用仍應閱讀成分與警語，並觀察自己的肌膚反應。',
    'manual', 'U.S. Food and Drug Administration',
    'https://www.fda.gov/cosmetics/resources-consumers-cosmetics/using-cosmetics-safely',
    'published', '依 FDA 官方消費者資訊改寫；標示規範依地區而異。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|「低敏」或「天然」都不是零過敏保證。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"cosmetic-claims","curation":"official-source-paraphrase"}'::jsonb
),
(
    'beauty_tip',
    '面膜是加分項，不是基礎保養的替代品。',
    '依膚況挑選並照標示時間使用；若出現刺痛、灼熱或搔癢，應立即洗掉並停止使用。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-secrets/routine/facial-masks-and-skin-care',
    'published', '依 AAD 官方衛教改寫；皮膚疾病仍需專業評估。',
    now(), now(), TRUE, 20,
    encode(digest('beauty_tip|面膜是加分項，不是基礎保養的替代品。', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"facial-mask","curation":"official-source-paraphrase"}'::jsonb
),
(
    'dermatologist_faq',
    '新保養品可以直接全臉使用嗎？',
    '建議先在小範圍依正常用量測試，每日兩次、持續 7 至 10 天；若紅、癢或腫就停用。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-secrets/prevent-skin-problems/test-skin-care-products',
    'published', '依 AAD 官方衛教改寫；嚴重或持續反應請就醫。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|新保養品可以直接全臉使用嗎？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"product-test","curation":"official-source-paraphrase"}'::jsonb
),
(
    'dermatologist_faq',
    '痘痘擠掉會好得比較快嗎？',
    '摳、擠痘痘可能加重發炎，增加色素沉著與疤痕風險；深層、疼痛或持續惡化時應看皮膚科。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/diseases/acne/skin-care/tips',
    'published', '依 AAD 官方衛教改寫；一般衛教，非個別診斷。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|痘痘擠掉會好得比較快嗎？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"acne","curation":"official-source-paraphrase"}'::jsonb
),
(
    'dermatologist_faq',
    '出油或長痘時，臉洗越多次越好嗎？',
    '通常一天溫和清潔兩次並在大量流汗後清洗即可；過度清潔或磨砂可能讓刺激更明顯。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/diseases/acne/skin-care/tips',
    'published', '依 AAD 官方衛教改寫；一般衛教，非個別診斷。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|出油或長痘時，臉洗越多次越好嗎？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"acne-cleansing","curation":"official-source-paraphrase"}'::jsonb
),
(
    'dermatologist_faq',
    '乾癢肌膚洗澡要注意什麼？',
    '可用溫水把洗澡控制在約 5 至 10 分鐘，輕拍乾後趁肌膚微濕擦上無香料保濕品。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-basics/dry/dermatologists-tips-relieve-dry-skin',
    'published', '依 AAD 官方衛教改寫；持續乾裂、流血或疼痛請就醫。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|乾癢肌膚洗澡要注意什麼？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"dry-skin","curation":"official-source-paraphrase"}'::jsonb
),
(
    'dermatologist_faq',
    '什麼樣的痣需要讓皮膚科醫師看看？',
    '若斑點新出現、與其他斑點不同，或持續改變、發癢、出血，應安排皮膚科評估。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/diseases/skin-cancer/abcdes-melanoma',
    'published', '依 AAD 官方衛教改寫；不以卡片內容判定良惡性。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|什麼樣的痣需要讓皮膚科醫師看看？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"mole-check","curation":"official-source-paraphrase"}'::jsonb
),
(
    'dermatologist_faq',
    '懷孕後，原本的保養品能照常用嗎？',
    '懷孕或備孕時應把保養品與藥品成分告知婦產科及皮膚科醫師；含 retinoid／retinol 的產品應避免自行續用。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-secrets/routine/pregnancy-skin-care',
    'published', '依 AAD 官方衛教改寫；孕期用藥與保養需由醫療專業人員個別確認。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|懷孕後，原本的保養品能照常用嗎？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"pregnancy","curation":"official-source-paraphrase","high_sensitivity":true}'::jsonb
),
(
    'dermatologist_faq',
    '每天擦防曬，重點要看什麼？',
    '戶外活動可選廣效、防水且 SPF 30 以上的防曬，並搭配遮蔭與衣物；約每兩小時及游泳、流汗後補擦。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-basics/care/skin-care-budget',
    'published', '依 AAD 官方衛教改寫；實際用法仍以產品標示為準。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|每天擦防曬，重點要看什麼？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"sun-protection","curation":"official-source-paraphrase"}'::jsonb
),
(
    'dermatologist_faq',
    '乾燥擦保濕還是刺痛，需要看醫師嗎？',
    '若乾燥持續不改善，或出現疼痛、裂口、流血、明顯灼刺感，應請皮膚科評估可能的皮膚問題。',
    'manual', 'American Academy of Dermatology',
    'https://www.aad.org/public/everyday-care/skin-care-basics/dry/pick-moisturizer',
    'published', '依 AAD 官方衛教改寫；一般衛教，非個別診斷。',
    now(), now(), TRUE, 20,
    encode(digest('dermatologist_faq|乾燥擦保濕還是刺痛，需要看醫師嗎？', 'sha256'), 'hex'),
    '{"language":"zh-TW","topic":"when-to-see-dermatologist","curation":"official-source-paraphrase"}'::jsonb
)
ON CONFLICT (content_hash) DO NOTHING;

-- Keep the original UI placeholder rows for audit history, but exclude them from
-- the public rotation now that reviewed, source-backed content is available.
UPDATE daily_contents
SET
    review_status = 'archived',
    is_active = FALSE,
    reviewer_notes = concat_ws(' ', reviewer_notes, '已由具官方來源的內容取代。'),
    updated_at = now()
WHERE source_url IS NULL
  AND source_name IS NULL
  AND reviewer_notes LIKE '由既有每日簽到頁固定文案移入%';

COMMIT;
