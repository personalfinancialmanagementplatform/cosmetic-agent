export const coreBranches = [
  { id: 'blocked-follicle', category: '形成原因', label: '形成粉刺', towardCenter: true },
  { id: 'salicylic-acid', category: '成分', label: '可改善', towardCenter: true },
  { id: 'moisturizing', category: '照護', label: '搭配照護', towardCenter: false },
  { id: 'harsh-exfoliation', category: '注意事項', label: '避免', towardCenter: false },
];

export function createOverviewLayout(width) {
  const w = Math.max(260, Number.isFinite(width) ? width : 320);
  const height = 336;
  const center = { id: 'closed-comedones', x: w / 2, y: 168, width: 68, height: 68 };
  const side = Math.min(108, (w - 36) / 2);
  const xs = [side / 2 + 8, w - side / 2 - 8];
  const nodes = coreBranches.map((branch, index) => ({
    ...branch, x: xs[index % 2], y: index < 2 ? 54 : 282, width: side, height: 58,
  }));
  const clip = (from, to, isCenter) => {
    const dx = to.x - from.x, dy = to.y - from.y;
    const distance = Math.hypot(dx, dy);
    const scale = isCenter ? 38 / distance : Math.min((from.width / 2 + 4) / Math.abs(dx), (from.height / 2 + 4) / Math.abs(dy));
    return { x: from.x + dx * scale, y: from.y + dy * scale };
  };
  const edges = nodes.map(node => {
    const rootEnd = clip(center, node, true), outerEnd = clip(node, center, false);
    return {
      id: node.id, source: node.towardCenter ? outerEnd : rootEnd,
      target: node.towardCenter ? rootEnd : outerEnd,
      label: node.label, labelX: (rootEnd.x + outerEnd.x) / 2,
      labelY: (rootEnd.y + outerEnd.y) / 2,
    };
  });
  return { width: w, height, center, nodes, edges };
}

export function relatedEdges(graph, branchId, limit = 4) {
  const validIds = new Set(graph.nodes.map(node => node.id));
  return graph.edges.filter(edge =>
    validIds.has(edge.source) && validIds.has(edge.target) &&
    (edge.source === branchId || edge.target === branchId) &&
    (branchId === graph.topic_id || (edge.source !== graph.topic_id && edge.target !== graph.topic_id))
  ).slice(0, limit);
}
