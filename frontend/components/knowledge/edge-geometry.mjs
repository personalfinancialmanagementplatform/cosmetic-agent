/**
 * Deterministic geometry for a circle graph. The text anchor is always the
 * actual t=.5 point of the returned path; the renderer can keep text horizontal.
 * No DOM, simulation, or measurement state is needed.
 */
const EPSILON = 1e-7;

function finite(value, name) {
  if (!Number.isFinite(value)) throw new TypeError(`${name} must be finite`);
  return value;
}

function nonnegative(value, fallback) {
  return Number.isFinite(value) && value >= 0 ? value : fallback;
}

/** A conservative width estimate; an exact measured labelWidth may override it. */
export function estimateLabelWidth(label, fontSize = 10) {
  const size = nonnegative(fontSize, 10);
  return Array.from(String(label ?? '')).reduce((width, char) => {
    if (/\s/u.test(char)) return width + size * 0.34;
    if (/[ilI.,'`:;!|]/u.test(char)) return width + size * 0.34;
    if (/[A-Z0-9]/u.test(char)) return width + size * 0.68;
    if (/[a-z]/u.test(char)) return width + size * 0.6;
    return width + size;
  }, 0);
}

function at(points, t) {
  const u = 1 - t;
  if (points.length === 3) {
    return {
      x: u * u * points[0].x + 2 * u * t * points[1].x + t * t * points[2].x,
      y: u * u * points[0].y + 2 * u * t * points[1].y + t * t * points[2].y,
    };
  }
  return {
    x: u ** 3 * points[0].x + 3 * u * u * t * points[1].x + 3 * u * t * t * points[2].x + t ** 3 * points[3].x,
    y: u ** 3 * points[0].y + 3 * u * u * t * points[1].y + 3 * u * t * t * points[2].y + t ** 3 * points[3].y,
  };
}

function rectangleClearance(rect, circle) {
  const dx = Math.max(rect.left - circle.x, 0, circle.x - rect.right);
  const dy = Math.max(rect.top - circle.y, 0, circle.y - rect.bottom);
  return Math.hypot(dx, dy) - circle.radius;
}

function labelClearanceBetween(a, b) {
  const dx = Math.max(a.left - b.right, b.left - a.right, 0);
  const dy = Math.max(a.top - b.bottom, b.top - a.bottom, 0);
  if (dx > 0 || dy > 0) return Math.hypot(dx, dy);
  return -Math.min(Math.min(a.right, b.right) - Math.max(a.left, b.left), Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
}

function extrema(points, dimension) {
  const values = points.map(point => point[dimension]);
  if (points.length === 3) {
    const denominator = values[0] - 2 * values[1] + values[2];
    return Math.abs(denominator) < EPSILON ? [] : [(values[0] - values[1]) / denominator];
  }
  const a = -values[0] + 3 * values[1] - 3 * values[2] + values[3];
  const b = 2 * (values[0] - 2 * values[1] + values[2]);
  const c = values[1] - values[0];
  if (Math.abs(a) < EPSILON) return Math.abs(b) < EPSILON ? [] : [-c / b];
  const discriminant = b * b - 4 * a * c;
  if (discriminant < 0) return [];
  return [(-b + Math.sqrt(discriminant)) / (2 * a), (-b - Math.sqrt(discriminant)) / (2 * a)];
}

function geometryBounds(points, rect) {
  const ts = [0, 1, ...extrema(points, 'x'), ...extrema(points, 'y')].filter(t => t >= 0 && t <= 1);
  const samples = ts.map(t => at(points, t));
  const minX = Math.min(rect.left, ...samples.map(point => point.x));
  const minY = Math.min(rect.top, ...samples.map(point => point.y));
  const maxX = Math.max(rect.right, ...samples.map(point => point.x));
  const maxY = Math.max(rect.bottom, ...samples.map(point => point.y));
  return { minX, minY, maxX, maxY, width: maxX - minX, height: maxY - minY };
}

function boundsOverflow(bounds, limits) {
  if (!limits) return 0;
  return Math.max(0, (limits.minX ?? -Infinity) - bounds.minX)
    + Math.max(0, (limits.minY ?? -Infinity) - bounds.minY)
    + Math.max(0, bounds.maxX - (limits.maxX ?? Infinity))
    + Math.max(0, bounds.maxY - (limits.maxY ?? Infinity));
}

function clipTowards(circle, control) {
  const dx = control.x - circle.x;
  const dy = control.y - circle.y;
  const length = Math.hypot(dx, dy);
  if (length < EPSILON) return { x: circle.x + circle.radius, y: circle.y };
  return { x: circle.x + dx * circle.radius / length, y: circle.y + dy * circle.radius / length };
}

function number(value) {
  return Object.is(value, -0) ? '0' : String(value);
}

function pathString(points) {
  const point = p => `${number(p.x)} ${number(p.y)}`;
  return `M ${point(points[0])} ${points.length === 3 ? 'Q' : 'C'} ${points.slice(1).map(point).join(' ')}`;
}

function isSameCircle(a, b) {
  if (a.id != null && b.id != null) return a.id === b.id;
  return a.x === b.x && a.y === b.y && a.radius === b.radius;
}

/**
 * Each edge keeps source→target direction. Candidate bows are independent of
 * direction, so reversing an edge reverses its path without moving its label.
 * Routing stays within a small corridor around the chord. If that corridor
 * cannot fit the text or clear nearby nodes, needsSpace asks the scene to
 * spread those nodes instead of drawing a long loop around the entire graph.
 */
export function createEdgeGeometry(options) {
  const {
    source, target, nodes = [], label = '', nodeRadius = 35, centerRadius = 34,
    fontSize = 10, labelPadding = 3, labelGap = 2, pathGap = 3, avoidLabels = [],
  } = options;
  const makeCircle = (node, name) => ({
    id: node.id,
    x: finite(node.x, `${name}.x`),
    y: finite(node.y, `${name}.y`),
    radius: nonnegative(node.radius, node.isCenter ? nonnegative(centerRadius, 34) : nonnegative(nodeRadius, 35)),
  });
  const startCircle = makeCircle(source, 'source');
  const endCircle = makeCircle(target, 'target');
  const circles = [startCircle, endCircle];
  for (const node of nodes) {
    const circle = makeCircle(node, 'node');
    if (!circles.some(existing => isSameCircle(existing, circle))) circles.push(circle);
  }
  const padding = nonnegative(labelPadding, 3);
  const size = nonnegative(fontSize, 10);
  const labelWidth = nonnegative(options.labelWidth, estimateLabelWidth(label, size)) + padding * 2;
  const labelHeight = nonnegative(options.labelHeight, size * 1.25) + padding * 2;
  const textGap = nonnegative(labelGap, 2);
  const lineGap = nonnegative(pathGap, 3);
  const dx = endCircle.x - startCircle.x;
  const dy = endCircle.y - startCircle.y;
  const length = Math.hypot(dx, dy);
  const coincident = length < EPSILON;
  const middle = { x: (startCircle.x + endCircle.x) / 2, y: (startCircle.y + endCircle.y) / 2 };
  let normal = coincident ? { x: 0, y: -1 } : { x: -dy / length, y: dx / length };
  if (normal.y > EPSILON || (Math.abs(normal.y) < EPSILON && normal.x < 0)) normal = { x: -normal.x, y: -normal.y };
  // Bound the *actual midpoint* displacement, not just the control point.
  // Keeping it under one node diameter avoids the wide detours that made short
  // relationship lines look like unrelated, graph-spanning arcs.
  const maxBow = coincident ? 48 : Math.min(72, Math.max(36, length * .22, labelHeight * 2));
  const bows = [0];
  const preferredSign = options.index % 2 === 1 ? -1 : 1;
  for (let amount = 6; amount <= maxBow; amount += amount < 96 ? 6 : 12) {
    bows.push(amount * preferredSign, -amount * preferredSign);
  }
  let best;
  let bestScore = Infinity;
  const candidates = bows.map(bow => ({ bow, skew: 0 }));
  // Small along-chord shifts can separate adjacent labels without making the
  // curve grow into a loop. Text stays at the actual curve midpoint.
  const tangent = { x: -normal.y, y: normal.x };
  const maxSkew = Math.min(24, Math.max(12, labelWidth * .25));
  if (avoidLabels.length) for (let offset = 12; offset <= maxSkew; offset += 12) {
    for (const skew of [-offset, offset]) for (const bow of bows) candidates.push({ bow, skew });
  }
  for (const { bow, skew } of candidates) {
    let points;
    if (coincident) {
      const direction = String(startCircle.id ?? '') <= String(endCircle.id ?? '') ? 1 : -1;
      const height = (Math.max(startCircle.radius, endCircle.radius) * 1.5 + Math.abs(bow) * 2) * (bow < 0 ? -1 : 1);
      const start = { x: startCircle.x + direction * startCircle.radius, y: startCircle.y };
      const end = { x: endCircle.x - direction * endCircle.radius, y: endCircle.y };
      points = [start, { x: start.x, y: start.y - height }, { x: end.x, y: end.y - height }, end];
    } else {
      const control = { x: middle.x + normal.x * bow * 2 + tangent.x * skew, y: middle.y + normal.y * bow * 2 + tangent.y * skew };
      // A control inside an endpoint circle makes its initial tangent inward.
      if (Math.hypot(control.x - startCircle.x, control.y - startCircle.y) <= startCircle.radius + EPSILON
        || Math.hypot(control.x - endCircle.x, control.y - endCircle.y) <= endCircle.radius + EPSILON) continue;
      points = [clipTowards(startCircle, control), control, clipTowards(endCircle, control)];
    }
    const labelPoint = at(points, 0.5);
    const labelRect = {
      x: labelPoint.x - labelWidth / 2, y: labelPoint.y - labelHeight / 2,
      left: labelPoint.x - labelWidth / 2, top: labelPoint.y - labelHeight / 2,
      right: labelPoint.x + labelWidth / 2, bottom: labelPoint.y + labelHeight / 2,
      width: labelWidth, height: labelHeight,
    };
    const clearance = Math.min(...circles.map(circle => rectangleClearance(labelRect, circle)));
    const labelClearance = Math.min(...avoidLabels.map(rect => labelClearanceBetween(labelRect, rect)));
    let pathClearance = Infinity;
    let endpointClearance = Infinity;
    for (let sample = 1; sample < 33; sample += 1) {
      const point = at(points, sample / 33);
      for (let circleIndex = 0; circleIndex < circles.length; circleIndex += 1) {
        const circle = circles[circleIndex];
        const distance = Math.hypot(point.x - circle.x, point.y - circle.y) - circle.radius;
        if (circleIndex < 2) endpointClearance = Math.min(endpointClearance, distance);
        else pathClearance = Math.min(pathClearance, distance);
      }
    }
    const labelCollisionFree = labelClearance >= textGap - EPSILON;
    const collisionFree = clearance >= textGap - EPSILON && labelCollisionFree;
    const pathCollisionFree = pathClearance >= lineGap - EPSILON && endpointClearance >= -EPSILON;
    const bounds = geometryBounds(points, labelRect);
    const overflow = boundsOverflow(bounds, options.bounds);
    // Prefer a safe, compact route within the bounded corridor. If all local
    // candidates collide, report it rather than growing an unbounded detour.
    const score = (collisionFree ? 0 : 1e12 + Math.max(0, textGap - clearance, textGap - labelClearance) * 1e8)
      + (pathCollisionFree ? 0 : 1e9 + Math.max(0, lineGap - pathClearance, -endpointClearance) * 1e6)
      + overflow * 100 + Math.abs(bow) + Math.abs(skew) * .5;
    if (score < bestScore) {
      bestScore = score;
      best = {
        d: pathString(points), labelX: labelPoint.x, labelY: labelPoint.y,
        kind: points.length === 3 ? 'quadratic' : 'cubic',
        start: points[0], end: points.at(-1), controlPoints: points.slice(1, -1),
        labelWidth, labelHeight, labelRect, bounds, bow, skew,
        clearance, labelClearance, pathClearance, endpointClearance,
        collisionFree, labelCollisionFree, pathCollisionFree, needsSpace: !collisionFree || !pathCollisionFree,
      };
    }
    if (collisionFree && pathCollisionFree && overflow === 0) break;
  }
  return best;
}

/** Compact positional adapter for callers that already have circle radii. */
export function edgeGeometry(source, target, label, options = {}) {
  return createEdgeGeometry({ ...options, source, target, label, nodes: options.others ?? options.nodes ?? [] });
}
