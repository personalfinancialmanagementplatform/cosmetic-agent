// 唯讀：本次四批節點應共 50 筆，關係應共 103 筆（含更新）。
WITH ["kg-topic-b2-rosacea-20261202", "kg-topic-b3-contact-sensitive-20261202", "kg-topic-b5-product-routine-20261202", "kg-topic-b1-b4-supplement-20261202"] AS batches
MATCH (n:BlinkKGv1)
WHERE coalesce(n.last_review_patch_id,n.knowledge_patch_id) IN batches
RETURN coalesce(n.last_review_patch_id,n.knowledge_patch_id) AS batch, count(n) AS nodes, collect(DISTINCT n.review_status) AS review_status, collect(DISTINCT n.publication_status) AS publication_status;

WITH ["kg-topic-b2-rosacea-20261202", "kg-topic-b3-contact-sensitive-20261202", "kg-topic-b5-product-routine-20261202", "kg-topic-b1-b4-supplement-20261202"] AS batches
MATCH (:BlinkKGv1)-[r]->(:BlinkKGv1)
WHERE coalesce(r.last_review_patch_id,r.knowledge_patch_id) IN batches
RETURN coalesce(r.last_review_patch_id,r.knowledge_patch_id) AS batch, count(r) AS relationships, collect(DISTINCT r.review_status) AS review_status, collect(DISTINCT r.publication_status) AS publication_status;

// 圖形：分別替換 center_id，可查看乾燥、酒糟、接觸皮膚炎、敏感、三種皮膚炎或產品反應。
WITH "concern_sensitive_skin_description" AS center_id
MATCH (n:BlinkKGv1 {id:center_id})-[r]-(m:BlinkKGv1)
WHERE r.user_visible = true AND r.publication_status = "published"
RETURN n,r,m LIMIT 100;
