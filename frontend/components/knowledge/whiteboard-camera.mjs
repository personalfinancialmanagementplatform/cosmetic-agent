/** Camera math in logical viewport pixels; world units remain unscaled. */
export const DEFAULT_MIN_SCALE = 0.4;
export const DEFAULT_MAX_SCALE = 1.8;

const finite = (value, fallback) => Number.isFinite(value) ? value : fallback;
export const clamp = (value, minimum, maximum) => Math.max(minimum, Math.min(maximum, value));

export function scaleLimits(minScale = DEFAULT_MIN_SCALE, maxScale = DEFAULT_MAX_SCALE) {
  const minimum = Math.max(0.01, finite(minScale, DEFAULT_MIN_SCALE));
  return { minScale: minimum, maxScale: Math.max(minimum, finite(maxScale, DEFAULT_MAX_SCALE)) };
}

export function normalizeBounds(bounds) {
  if (!bounds || ![bounds.minX, bounds.minY, bounds.maxX, bounds.maxY].every(Number.isFinite)) return null;
  return {
    minX: Math.min(bounds.minX, bounds.maxX), minY: Math.min(bounds.minY, bounds.maxY),
    maxX: Math.max(bounds.minX, bounds.maxX), maxY: Math.max(bounds.minY, bounds.maxY),
  };
}

export function clampCamera(camera, bounds = null, options = {}) {
  const { minScale, maxScale } = scaleLimits(options.minScale, options.maxScale);
  const scale = clamp(finite(camera.scale, 1), minScale, maxScale);
  const width = Math.max(1, finite(camera.width, 1));
  const height = Math.max(1, finite(camera.height, 1));
  // An infinite whiteboard may pan freely past its content. `bounds` remains in
  // the public signature for compatibility; only zoom and finite values clamp.
  const x = finite(camera.x, 0), y = finite(camera.y, 0);
  return { x, y, scale, width, height };
}

/** Convert screen event coordinates through an ancestor's CSS zoom/scale. */
export function screenToLogical(point, rect, viewport) {
  const ratioX = rect && rect.width > 0 ? viewport.width / rect.width : 1;
  const ratioY = rect && rect.height > 0 ? viewport.height / rect.height : 1;
  return { x: (point.x - (rect?.left ?? 0)) * ratioX, y: (point.y - (rect?.top ?? 0)) * ratioY };
}

/** Use the larger ratio so both fitted axes retain at least screenPadding. */
export function screenPaddingToLogical(screenPadding, rect, viewport) {
  const ratioX = rect && rect.width > 0 ? viewport.width / rect.width : 1;
  const ratioY = rect && rect.height > 0 ? viewport.height / rect.height : 1;
  return Math.max(0, finite(screenPadding, 28)) * Math.max(ratioX, ratioY);
}

export function fitCamera(bounds, viewport, options = {}) {
  const content = normalizeBounds(bounds);
  const { minScale, maxScale } = scaleLimits(options.minScale, options.maxScale ?? 1);
  const width = Math.max(1, finite(viewport.width, 1));
  const height = Math.max(1, finite(viewport.height, 1));
  if (!content) return clampCamera({ x: width / 2, y: height / 2, scale: 1, width, height }, null, { minScale, maxScale });
  const padding = clamp(finite(options.padding, 28), 0, Math.max(0, Math.min(width, height) / 2 - 1));
  const scale = clamp(Math.min(
    (width - padding * 2) / Math.max(1, content.maxX - content.minX),
    (height - padding * 2) / Math.max(1, content.maxY - content.minY),
    maxScale,
  ), minScale, maxScale);
  return {
    x: width / 2 - (content.minX + content.maxX) / 2 * scale,
    y: height / 2 - (content.minY + content.maxY) / 2 * scale,
    scale, width, height,
  };
}

/** Anchor may move during a pinch: preserve the same world point beneath it. */
export function zoomCamera(camera, factor, anchor, previousAnchor = anchor, options = {}) {
  const limits = scaleLimits(options.minScale, options.maxScale);
  const oldScale = Math.max(0.01, finite(camera.scale, 1));
  const scale = clamp(oldScale * Math.max(0.001, finite(factor, 1)), limits.minScale, limits.maxScale);
  const worldX = (previousAnchor.x - camera.x) / oldScale;
  const worldY = (previousAnchor.y - camera.y) / oldScale;
  return { ...camera, x: anchor.x - worldX * scale, y: anchor.y - worldY * scale, scale };
}

export function panCamera(camera, dx, dy) {
  return { ...camera, x: camera.x + finite(dx, 0), y: camera.y + finite(dy, 0) };
}

export function pointerPair(points) {
  if (points.length < 2) return null;
  const [a, b] = points;
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)) };
}
