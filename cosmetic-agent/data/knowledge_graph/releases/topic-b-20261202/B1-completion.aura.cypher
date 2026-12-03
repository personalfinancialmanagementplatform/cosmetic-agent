// Aura / neo4j / Cypher 25. Execute this entire file as ONE statement.
// No Python, APOC, external calls, deletes, or model inference.
// Review covers the B1 descriptions and relationships below, not clinical approval.
// Existing relationship identities and unrelated properties are preserved.
// If preflight fails, returns no rows and performs no writes.
WITH
[
 {id:'aad_dry_skin_care',title:'AAD — Dermatologists top tips for relieving dry skin',url:'https://www.aad.org/public/everyday-care/skin-care-basics/dry/dermatologists-tips-relieve-dry-skin'},
 {id:'aad_pick_moisturizer_2026',title:'AAD — How to pick the right moisturizer for your skin',url:'https://www.aad.org/public/everyday-care/skin-care-basics/dry/pick-moisturizer'},
 {id:'aad_dry_skin_treatment',title:'AAD — Dry skin: Diagnosis and treatment',url:'https://www.aad.org/public/diseases/a-z/dry-skin-treatment'},
 {id:'aad_face_mask_care',title:'AAD — Do facial masks work?',url:'https://www.aad.org/public/everyday-care/skin-care-secrets/routine/facial-masks-and-skin-care'}
] AS sources,
[
 {id:'concern_dry_flaky_skin',kind:'SkinConcern',name:'乾燥脫皮',refs:[0],description:'皮膚乾燥並可能有脫屑的膚況描述；一般照護可包括溫和清潔及保濕，不等於特定疾病診斷。'},
 {id:'care_gentle_fragrance_free_cleansing',kind:'CareNeed',name:'溫和無香精清潔',refs:[0],description:'乾燥肌可選擇溫和、無香精的清潔產品，避免過度清潔。'},
 {id:'need_hydration',kind:'CareNeed',name:'保濕',refs:[0,1],description:'維持皮膚水分的照護需求；產品選擇需考慮膚況與配方。'},
 {id:'function_hydration',kind:'Function',name:'保濕補水',refs:[1,2],description:'協助皮膚維持水分的作用分類，不代表所有配方具有相同效果。'},
 {id:'function_emollient',kind:'Function',name:'柔潤',refs:[1],description:'使肌膚較柔軟、平滑的作用；柔潤與封閉鎖水不是同一概念。'},
 {id:'ingredient_glycerin',kind:'Ingredient',name:'甘油',refs:[0],description:'甘油是乾燥肌保濕產品可留意的成分之一；實際效果取決於配方。'},
 {id:'ingredient_hyaluronic_acid',kind:'Ingredient',name:'玻尿酸',refs:[0,3],description:'玻尿酸具有協助維持皮膚水分的作用；不代表任何單一產品皆適合所有人。'},
 {id:'ingredient_ceramide',kind:'Ingredient',name:'神經醯胺',refs:[2,3],description:'神經醯胺可用於保濕及皮膚屏障照護相關配方；不表示特定產品的治療效果。'},
 {id:'care_skin_barrier_support',kind:'CareNeed',name:'皮膚屏障照護',refs:[2],description:'透過合適的保濕照護協助維持皮膚外層狀態；不是疾病治療承諾。'}
] AS nodes,
[
 {id:'dry-flaky-skin-needs-hydration',s:'concern_dry_flaky_skin',rel:'RELEVANT_TO_CARE',t:'need_hydration',refs:[0],locator:'How to treat dry skin — Apply moisturizer several times a day',claim:'乾燥肌的一般照護包括使用保濕產品。'},
 {id:'dry-flaky-skin-needs-gentle-cleansing',s:'concern_dry_flaky_skin',rel:'RELEVANT_TO_CARE',t:'care_gentle_fragrance_free_cleansing',refs:[0],locator:'Gentle cleanser; Gentle, fragrance-free skin care products',claim:'乾燥肌的一般照護可選溫和、無香精的清潔產品。'},
 {id:'dry-flaky-skin-needs-barrier-support',s:'concern_dry_flaky_skin',rel:'RELEVANT_TO_CARE',t:'care_skin_barrier_support',refs:[2],locator:'How do dermatologists treat excessively dry skin? — Moisturizer',claim:'來源描述合適保濕配方可補充水分及修復皮膚外層；本圖將此歸類為屏障照護方向。'},
 {id:'b1-ceramide-supports-barrier-care',s:'ingredient_ceramide',rel:'SUPPORTS_NEED',t:'care_skin_barrier_support',refs:[3],locator:'Facial mask ingredients for dry or sensitive skin — Ceramides',claim:'來源在面膜成分情境描述神經醯胺有助皮膚屏障；不外推所有產品的效果。'},
 {id:'curated_ingredient_ceramide__supports_need__need_hydration',s:'ingredient_ceramide',rel:'SUPPORTS_NEED',t:'need_hydration',refs:[2],locator:'How do dermatologists treat excessively dry skin? — Moisturizer',claim:'神經醯胺是乾燥肌保濕配方可使用的成分之一，效果需依整體配方評估。'},
 {id:'curated_ingredient_glycerin__supports_need__need_hydration',s:'ingredient_glycerin',rel:'SUPPORTS_NEED',t:'need_hydration',refs:[0],locator:'What skin care products are best for dry skin? — Ointment or cream',claim:'甘油列於乾燥肌保濕產品可留意的成分。'},
 {id:'curated_ingredient_hyaluronic_acid__supports_need__need_hydration',s:'ingredient_hyaluronic_acid',rel:'SUPPORTS_NEED',t:'need_hydration',refs:[0,3],locator:'Dry skin products; Facial mask ingredients for dry or sensitive skin',claim:'玻尿酸可作為保濕產品的相關成分，來源亦描述其維持水分的作用。'},
 {id:'curated_ingredient_hyaluronic_acid__has_function__function_hydration',s:'ingredient_hyaluronic_acid',rel:'HAS_FUNCTION',t:'function_hydration',refs:[3],locator:'Facial mask ingredients for dry or sensitive skin — Hyaluronic acid',claim:'來源在面膜成分情境描述玻尿酸有助維持皮膚水分。'},
 {id:'curated_need_hydration__requires_function__function_hydration',s:'need_hydration',rel:'REQUIRES_FUNCTION',t:'function_hydration',refs:[2],locator:'How do dermatologists treat excessively dry skin? — Moisturizer',claim:'本圖將保濕照護與維持水分作用連結；這是功能分類，不是每項產品的必要條件。'},
 {id:'curated_need_hydration__requires_function__function_emollient',s:'need_hydration',rel:'REQUIRES_FUNCTION',t:'function_emollient',refs:[1],locator:'First, know your emollient options',claim:'保濕產品可包含使皮膚柔軟平滑的柔潤作用；本關係不表示每項產品都必須具備。'}
] AS edges

// Preflight: eight existing endpoints are required; only barrier care may be new.
UNWIND nodes AS row
OPTIONAL MATCH (n:BlinkKGv1)
WHERE n.id = row.id OR n.kg_id = row.id
WITH sources, nodes, edges, row, collect(n) AS found
WITH sources, nodes, edges, collect(
 size(found) <= 1
 AND (row.id = 'care_skin_barrier_support' OR size(found) = 1)
 AND all(n IN found WHERE
   coalesce(n.id = row.id, false)
   AND coalesce(n.kg_id, row.id) = row.id
   AND coalesce(n.entity_type, row.kind) = row.kind
   AND coalesce(n.type, row.kind) = row.kind)
) AS checks
WHERE all(ok IN checks WHERE ok)

// Match relationships by endpoints + type, not by an assumed r.id.
UNWIND edges AS row
OPTIONAL MATCH (a:BlinkKGv1)-[r]->(b:BlinkKGv1)
WHERE a.id = row.s AND b.id = row.t AND type(r) = row.rel
WITH sources, nodes, edges, row, collect(r) AS found
WITH sources, nodes, edges, collect(
 size(found) <= 1
 AND all(r IN found WHERE
   r.id IS NULL OR r.kg_edge_id IS NULL OR r.id = r.kg_edge_id)
) AS checks
WHERE all(ok IN checks WHERE ok)

// Publish only the nine named B1 concepts with the descriptions above.
UNWIND nodes AS row
MERGE (n:BlinkKGv1 {id:row.id})
ON CREATE SET n:CareNeed,
 n.owner = 'B', n.work_package = 'B1',
 n.knowledge_patch_id = 'kg-topic-b1-completion-20261202'
SET n.kg_id = row.id,
 n.entity_type = row.kind, n.type = row.kind,
 n.name = row.name, n.display_name = row.name, n.short_label = row.name,
 n.normalized_name = coalesce(n.normalized_name, row.name),
 n.description = row.description,
 n.source_ids = reduce(acc = coalesce(n.source_ids, []), i IN row.refs |
   CASE WHEN sources[i].id IN acc THEN acc ELSE acc + [sources[i].id] END),
 n.evidence_urls = [i IN row.refs | sources[i].url],
 n.evidence_titles = [i IN row.refs | sources[i].title],
 n.review_status = 'verified', n.publication_status = 'published',
 n.review_scope = 'general-education', n.clinical_approval = false,
 n.reviewed_by = 'source-check-20261202', n.reviewed_at = '2026-12-02',
 n.last_review_patch_id = 'kg-topic-b1-completion-20261202'
FOREACH (_ IN CASE WHEN row.id = 'function_emollient' THEN [1] ELSE [] END |
 SET n.aliases = reduce(acc = [v IN coalesce(n.aliases, []) WHERE v <> '柔潤鎖水'], v IN ['柔潤','Emollient','emollient'] |
   CASE WHEN v IN acc THEN acc ELSE acc + [v] END)
)
WITH sources, edges, count(n) AS node_count

// One existing relationship is reused per directed triple; missing ones are added.
UNWIND edges AS row
MATCH (a:BlinkKGv1 {id:row.s}), (b:BlinkKGv1 {id:row.t})
MERGE (a)-[r:$(row.rel)]->(b)
ON CREATE SET r.knowledge_patch_id = 'kg-topic-b1-completion-20261202',
 r.owner = 'B', r.work_package = 'B1'
SET r.id = coalesce(r.id, r.kg_edge_id, row.id),
 r.kg_edge_id = coalesce(r.kg_edge_id, r.id, row.id),
 r.source = row.s, r.target = row.t, r.relation = row.rel,
 r.label = CASE row.rel
   WHEN 'RELEVANT_TO_CARE' THEN '照護方向'
   WHEN 'SUPPORTS_NEED' THEN '支持照護需求'
   WHEN 'HAS_FUNCTION' THEN '成分作用'
   ELSE '相關作用方向' END,
 r.source_ids = reduce(acc = coalesce(r.source_ids, []), i IN row.refs |
   CASE WHEN sources[i].id IN acc THEN acc ELSE acc + [sources[i].id] END),
 r.evidence_urls = [i IN row.refs | sources[i].url],
 r.evidence_titles = [i IN row.refs | sources[i].title],
 r.source_locator = row.locator, r.evidence_reference = row.claim,
 r.scope_limits = ['一般衛教與圖譜分類，不是疾病診斷或用藥建議。','成分作用不等於每項商品的效果；需考慮配方與個人狀況。'],
 r.review_status = 'verified', r.publication_status = 'published',
 r.evidence_status = 'verified', r.user_visible = true,
 r.review_scope = 'general-education', r.clinical_approval = false,
 r.reviewed_by = 'source-check-20261202', r.reviewed_at = '2026-12-02',
 r.last_review_patch_id = 'kg-topic-b1-completion-20261202'
RETURN 'B1_COMPLETION_APPLIED' AS result,
 node_count AS reviewed_nodes, count(r) AS reviewed_relationships;
