// 每段分開執行；預期節點 20，關係 55。
MATCH (n:BlinkKGv1)
WHERE n.knowledge_patch_id = 'kg-topic-b3-ingredients-expansion-20261202'
RETURN n.entity_type AS type, count(n) AS count;

MATCH (:BlinkKGv1)-[r]->(:BlinkKGv1)
WHERE r.knowledge_patch_id = 'kg-topic-b3-ingredients-expansion-20261202'
RETURN type(r) AS relationship_type, count(r) AS count;

MATCH (n:BlinkKGv1)
WHERE n.knowledge_patch_id = 'kg-topic-b3-ingredients-expansion-20261202'
RETURN n.id AS id, n.name AS name, n.inci_name AS inci_name,
       n.review_status AS review_status, n.publication_status AS publication_status
ORDER BY name;

MATCH (a:BlinkKGv1)-[r]->(b:BlinkKGv1)
WHERE r.knowledge_patch_id = 'kg-topic-b3-ingredients-expansion-20261202'
RETURN a,r,b;
