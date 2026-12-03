// Run the following read-only statements separately in Aura.
// Expected: 5 new nodes, all 5 verified/published.
MATCH (n:BlinkKGv1)
WHERE n.knowledge_patch_id = 'kg-topic-b4-dermatitis-20261202'
RETURN count(n) AS new_nodes,
 sum(CASE WHEN n.review_status='verified' AND n.publication_status='published'
   THEN 1 ELSE 0 END) AS published_nodes;

// Expected: 15 new relationships, all 15 verified/published.
MATCH (a:BlinkKGv1)-[r]->(b:BlinkKGv1)
WHERE r.knowledge_patch_id = 'kg-topic-b4-dermatitis-20261202'
RETURN count(r) AS new_relationships,
 sum(CASE WHEN r.review_status='verified' AND r.publication_status='published'
   AND r.evidence_status='verified' AND r.user_visible=true
   THEN 1 ELSE 0 END) AS published_relationships;

// Visualize the three distinct B4 centers, including their previous relations.
MATCH p=(a:BlinkKGv1)-[r]->(b:BlinkKGv1)
WHERE a.id IN ['concern_atopic_dermatitis','concern_perioral_dermatitis','concern_seborrheic_dermatitis']
  AND r.review_status='verified' AND r.publication_status='published'
RETURN p;
