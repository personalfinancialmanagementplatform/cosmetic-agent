/** Stable parent coordinates and compact, progressively disclosed neighborhoods. */
const STEP = 165;
const MIN_SEPARATION = 112;
const angleDistance = (a, b) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)));

export function createRegistry(graph, viewport) {
  // A phone may scroll this small world horizontally. It must not compress the
  // circle-to-circle gaps until the relationship text no longer fits.
  const width = Math.max(420, viewport.width);
  const height = Math.max(440, viewport.height);
  const center = { x: width / 2, y: Math.max(220, Math.min(300, height / 2)) };
  const positions = new Map([[graph.center.id, center]]);
  graph.nodes.slice(0, 4).forEach((node, index) => {
    const angle = -Math.PI / 2 + index / 4 * Math.PI * 2;
    positions.set(node.id, { x: center.x + Math.cos(angle) * STEP, y: center.y + Math.sin(angle) * STEP });
  });
  return { positions, width, height, neighborhoods: new Map() };
}

export function nextPath(path, rootId, id) {
  if (id === rootId) return [];
  const existing = path.indexOf(id);
  return existing >= 0 ? path.slice(0, existing + 1) : [...(path.length ? path : [rootId]), id];
}

function distanceToSegment(point, a, b) {
  const dx = b.x - a.x, dy = b.y - a.y;
  const t = Math.max(0, Math.min(1, ((point.x - a.x) * dx + (point.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(point.x - a.x - t * dx, point.y - a.y - t * dy);
}

function compactPosition(anchor, occupied, preferredAngle) {
  let best, score = Infinity;
  // Bounded radial search: a new node cannot drift farther right for every
  // previously visited hidden node. The scene can grow in every direction.
  for (const radius of [STEP, 195, 225, 255, 285]) {
    for (let index = 0; index < 48; index += 1) {
      const angle = index * Math.PI / 24;
      const point = { x: anchor.x + Math.cos(angle) * radius, y: anchor.y + Math.sin(angle) * radius };
      const clearance = Math.min(...occupied.map(other => Math.hypot(point.x - other.x, point.y - other.y)));
      if (clearance < MIN_SEPARATION) continue;
      const crossings = occupied.filter(other => Math.hypot(other.x - anchor.x, other.y - anchor.y) > 1 && distanceToSegment(other, anchor, point) < 48).length;
      const candidateScore = crossings * 10000 + (radius - STEP) * 1.5 + angleDistance(angle, preferredAngle) * 30;
      if (candidateScore < score) { score = candidateScore; best = point; }
    }
  }
  // Seventeen editorial nodes fit the bounded search above, including cached
  // branches. This final finite ring also supports a denser future topic.
  if (!best) {
    for (let index = 0; index < 72; index += 1) {
      const angle = preferredAngle + index * Math.PI / 36;
      const point = { x: anchor.x + Math.cos(angle) * 330, y: anchor.y + Math.sin(angle) * 330 };
      if (occupied.every(other => Math.hypot(point.x - other.x, point.y - other.y) >= MIN_SEPARATION)) return point;
    }
    throw new RangeError('This neighborhood needs fewer simultaneous nodes.');
  }
  return best;
}

export function buildScene(registry, graph, path, relationsFor, otherBranches = false) {
  const rootId = graph.center.id;
  const focusedId = path.length ? path[path.length - 1] : rootId;
  const rootRelations = relationsFor(rootId);
  const defaultIds = new Set(graph.nodes.slice(0, 4).map(node => node.id));
  const extras = rootRelations.filter(edge => !defaultIds.has(edge.source === rootId ? edge.target : edge.source));
  const relations = path.length ? relationsFor(focusedId) : otherBranches ? extras : graph.edges;
  const nodeById = new Map([[rootId, graph.center], ...graph.nodes.map(node => [node.id, node])]);
  const sceneEdges = new Map();
  const visibleIds = new Set([rootId, ...path]);
  function addEdge(edge) {
    if (edge.sourceNode) nodeById.set(edge.source, edge.sourceNode);
    if (edge.targetNode) nodeById.set(edge.target, edge.targetNode);
    visibleIds.add(edge.source); visibleIds.add(edge.target); sceneEdges.set(edge.id, edge);
  }
  // Keep the original main branches as a pale outline. Their actual links back
  // to the topic preserve orientation while a selected neighborhood grows.
  if (path.length) for (const edge of graph.edges) addEdge(edge);
  for (const edge of relations) addEdge(edge);
  for (const edge of rootRelations) {
    nodeById.set(edge.sourceNode.id, edge.sourceNode); nodeById.set(edge.targetNode.id, edge.targetNode);
  }
  // Retain real parent links; never invent a direct relationship for a route.
  for (let index = 1; index < path.length; index += 1) {
    const edge = relationsFor(path[index]).find(item => (item.source === path[index - 1] && item.target === path[index]) || (item.target === path[index - 1] && item.source === path[index]));
    if (edge) addEdge(edge);
  }
  const sceneKey = path.join('/') + (otherBranches ? '/other' : '/overview');
  registry.neighborhoods ??= new Map();
  let local = registry.neighborhoods.get(sceneKey);
  if (!local) {
    // If a nearby side neighbor was explicitly expanded, it becomes an
    // ancestor at that same visible position, not its older off-screen slot.
    const parent = registry.neighborhoods.get(path.slice(0, -1).join('/') + '/overview');
    local = new Map([...(parent ?? [])].filter(([id]) => path.includes(id)));
    registry.neighborhoods.set(sceneKey, local);
  }
  const anchor = local.get(focusedId) ?? registry.positions.get(focusedId) ?? registry.positions.get(rootId);
  const missing = [...visibleIds].filter(id => !registry.positions.has(id));
  missing.forEach((id, index) => {
    // Fan children below the focus where there is room, then use nearby side
    // or upper slots. Each link stays local rather than becoming a long column.
    const preferredAngle = Math.PI / 2 + (index - (missing.length - 1) / 2) * Math.PI / 3;
    registry.positions.set(id, compactPosition(anchor, [...registry.positions.values(), ...local.values()], preferredAngle));
  });
  const positions = new Map([...visibleIds].map(id => [id, registry.positions.get(id)]));
  for (const [id, point] of local) if (visibleIds.has(id)) positions.set(id, point);
  // A previously visited *side* neighbor can be very far away in a cyclic
  // graph. Give it a cached position in this neighborhood; root, its original
  // branches and every ancestor stay fixed, and returning restores this view.
  if (path.length) {
    const pinned = new Set([rootId, focusedId, ...path, ...defaultIds]);
    const actualAnchor = positions.get(focusedId);
    for (const edge of relations) {
      const id = edge.source === focusedId ? edge.target : edge.source;
      const point = positions.get(id);
      if (!point || pinned.has(id) || Math.hypot(point.x - actualAnchor.x, point.y - actualAnchor.y) <= 340) continue;
      const others = [...positions.entries()].filter(([otherId]) => otherId !== id).map(([, point]) => point);
      const next = compactPosition(actualAnchor, others, Math.PI / 2);
      positions.set(id, next); local.set(id, next);
    }
  }
  const activeIds = new Set([focusedId]);
  for (const edge of relations) { activeIds.add(edge.source); activeIds.add(edge.target); }
  const nodes = [...visibleIds].map(id => ({ ...nodeById.get(id), ...positions.get(id), isCenter: id === rootId, isContext: path.length > 0 && !activeIds.has(id) }));
  const edges = [...sceneEdges.values()].map(edge => ({ ...edge, label: edge.relation_label ?? edge.label ?? '', isContext: path.length > 0 && edge.source !== focusedId && edge.target !== focusedId }));
  registry.width = Math.max(registry.width, ...nodes.map(point => point.x + 60));
  registry.height = Math.max(registry.height, ...nodes.map(point => point.y + 60));
  return { nodes, edges, width: registry.width, height: registry.height, focusedId, newIds: missing, extraCount: extras.length };
}
