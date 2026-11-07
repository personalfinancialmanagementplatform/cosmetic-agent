export interface EdgeNode {
  id?: string;
  x: number;
  y: number;
  radius?: number;
  isCenter?: boolean;
}
export interface EdgePoint { x: number; y: number }
export interface EdgeLabelRect { left: number; top: number; right: number; bottom: number }
export interface EdgeBounds {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
  width: number;
  height: number;
}
export interface EdgeOptions {
  source: EdgeNode;
  target: EdgeNode;
  nodes?: readonly EdgeNode[];
  label?: string;
  nodeRadius?: number;
  centerRadius?: number;
  fontSize?: number;
  labelPadding?: number;
  /** Measured text dimensions, before labelPadding is added. */
  labelWidth?: number;
  labelHeight?: number;
  labelGap?: number;
  pathGap?: number;
  /** Padded rectangles of relationship labels already placed in this scene. */
  avoidLabels?: readonly EdgeLabelRect[];
  index?: number;
  bounds?: Partial<Pick<EdgeBounds, 'minX' | 'minY' | 'maxX' | 'maxY'>>;
}
export interface EdgeGeometry {
  d: string;
  labelX: number;
  labelY: number;
  kind: 'quadratic' | 'cubic';
  start: EdgePoint;
  end: EdgePoint;
  controlPoints: EdgePoint[];
  labelWidth: number;
  labelHeight: number;
  labelRect: { x: number; y: number; left: number; top: number; right: number; bottom: number; width: number; height: number };
  bounds: EdgeBounds;
  bow: number;
  skew: number;
  /** Minimum signed clearance of the padded horizontal label from all circles. */
  clearance: number;
  /** Signed clearance from previously placed labels (Infinity when none). */
  labelClearance: number;
  /** Sampled clearance from non-endpoint circles (Infinity when none). */
  pathClearance: number;
  endpointClearance: number;
  collisionFree: boolean;
  labelCollisionFree: boolean;
  pathCollisionFree: boolean;
  /** No safe route fits the compact corridor; the scene must add node spacing. */
  needsSpace: boolean;
}
export function estimateLabelWidth(label: string, fontSize?: number): number;
export function createEdgeGeometry(options: EdgeOptions): EdgeGeometry;
export function edgeGeometry(source: EdgeNode, target: EdgeNode, label: string, options?: Omit<EdgeOptions, 'source' | 'target' | 'label'> & { others?: readonly EdgeNode[] }): EdgeGeometry;
