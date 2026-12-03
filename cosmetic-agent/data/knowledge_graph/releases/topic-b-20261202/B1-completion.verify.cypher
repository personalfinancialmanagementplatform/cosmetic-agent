// Read-only. Expected: reviewed_nodes=9, reviewed_relationships=10,
// nodes_ok=true, relationships_ok=true. This does not verify website visibility.
WITH 'kg-topic-b1-completion-20261202' AS batch
MATCH (n:BlinkKGv1)
WHERE n.last_review_patch_id = batch
WITH batch, collect(n) AS nodes
MATCH (a:BlinkKGv1)-[r]->(b:BlinkKGv1)
WHERE r.last_review_patch_id = batch
WITH nodes, collect({source:a.id,relation:type(r),target:b.id,
 id:r.id,kg_edge_id:r.kg_edge_id,review_status:r.review_status,
 publication_status:r.publication_status,evidence_urls:r.evidence_urls,
 evidence_status:r.evidence_status,user_visible:r.user_visible}) AS edges
RETURN size(nodes) AS reviewed_nodes,
 size(edges) AS reviewed_relationships,
 size(nodes) = 9 AND all(n IN nodes WHERE
   coalesce(n.review_status = 'verified' AND n.publication_status = 'published'
     AND size(n.evidence_urls) > 0, false)) AS nodes_ok,
 size(edges) = 10 AND all(e IN edges WHERE
   coalesce(e.review_status = 'verified' AND e.publication_status = 'published'
     AND e.evidence_status = 'verified' AND e.user_visible = true
     AND e.id = e.kg_edge_id AND size(e.evidence_urls) > 0, false)) AS relationships_ok,
 edges AS relationships;
