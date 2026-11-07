/** Curated data only. These records are editorial mappings, not clinical review. */
const TYPE_MAP = {
  skin_concern: 'SkinConcern', mechanism: 'Trigger', ingredient: 'Ingredient',
  medication: 'DrugActiveIngredient', active_agent: 'Ingredient', caution: 'SafetyWarning',
  care: 'CareNeed', product_property: 'CareNeed', behavior: 'Trigger', follow_up: 'SafetyWarning',
};
const CATEGORY_TYPES = {
  all: null, ingredient: ['Ingredient'], concern: ['SkinConcern'],
  care: ['CareNeed'], drug: ['DrugActiveIngredient'],
};
const ALIASES = {
  'closed-comedones': ['內包粉刺', '白頭粉刺', '閉口粉刺', '閉鎖型粉刺', 'closed comedones', 'whiteheads'],
  'salicylic-acid': ['BHA', 'salicylic acid', '水杨酸'],
  adapalene: ['Adapalene'],
  'azelaic-acid': ['azelaic acid', '壬二酸'],
  noncomedogenic: ['不致粉刺保養', '不致粉刺', 'non-comedogenic'],
  moisturizing: ['保濕', '保湿', '保濕需求'],
  'gentle-cleansing': ['溫和洗臉'],
};
const DEFAULT_BRANCHES = ['blocked-follicle', 'salicylic-acid', 'moisturizing', 'harsh-exfoliation'];
const normalize = value => value.normalize('NFKC').toLocaleLowerCase().replace(/[\s·・_-]/g, '');

export function createCuratedModel(topic) {
  const nodes = topic.nodes.map(node => ({
    id: node.id, name: node.label, type: TYPE_MAP[node.type] ?? 'CareNeed',
    description: node.description,
    properties: { source_ids: node.source_ids, original_type: node.type },
  }));
  const byId = new Map(nodes.map(node => [node.id, node]));
  const byQuery = new Map();
  for (const node of nodes) {
    for (const name of [node.name, ...(ALIASES[node.id] ?? [])]) byQuery.set(normalize(name), node.id);
  }
  const edges = topic.edges.map(edge => ({
    id: edge.id, source: edge.source, target: edge.target,
    relation: edge.relation, relation_label: edge.label,
    evidence_status: 'source-supported-editorial', source_ids: edge.source_ids,
  }));
  const related = id => edges.filter(edge => edge.source === id || edge.target === id);
  const suggestions = category => {
    const kinds = CATEGORY_TYPES[category] ?? null;
    return ['closed-comedones', 'salicylic-acid', 'moisturizing', 'adapalene', 'gentle-cleansing', 'azelaic-acid']
      .map(id => byId.get(id)).filter(node => node && (!kinds || kinds.includes(node.type)))
      .map(node => node.name).slice(0, 4);
  };
  function query(text, category = 'all') {
    const id = byQuery.get(normalize(text));
    const center = id ? byId.get(id) : undefined;
    const kinds = CATEGORY_TYPES[category] ?? null;
    if (!center || (kinds && !kinds.includes(center.type))) return null;
    const adjacentIds = related(id).map(edge => edge.source === id ? edge.target : edge.source);
    const ordered = id === topic.topic_id
      ? [...DEFAULT_BRANCHES, ...adjacentIds]
      : adjacentIds;
    const visibleIds = [...new Set(ordered)].filter(other => other !== id).slice(0, 4);
    const visibleSet = new Set([id, ...visibleIds]);
    return {
      center, nodes: visibleIds.map(other => byId.get(other)).filter(Boolean),
      edges: related(id).filter(edge => visibleSet.has(edge.source) && visibleSet.has(edge.target)),
      resolution: { query: text, strategy: 'curated-json', interpreted_query: center.name,
        input_was_rewritten: normalize(text) !== normalize(center.name), query_mode: 'single' },
    };
  }
  return {
    query, suggestions,
    node: id => byId.get(id) ?? null,
    relations: id => related(id).map(edge => ({
      ...edge, sourceNode: byId.get(edge.source), targetNode: byId.get(edge.target),
    })),
    sources(nodeId, edgeId) {
      const edge = edgeId ? edges.find(item => item.id === edgeId) : null;
      const ids = new Set(edge?.source_ids ?? byId.get(nodeId)?.properties.source_ids ?? []);
      return topic.sources.filter(source => ids.has(source.id));
    },
  };
}
