import type { CuratedGraph, CuratedNode, CuratedEdge } from "./curated-model.mjs";
export type Point = {x: number; y: number};
export type SceneNode = CuratedNode & Point & {isCenter: boolean; isContext: boolean};
export type Relation = CuratedEdge & {sourceNode: CuratedNode; targetNode: CuratedNode};
export type SceneEdge = CuratedEdge & {label: string; isContext: boolean};
export type Registry = {positions: Map<string, Point>; width: number; height: number; neighborhoods?: Map<string, Map<string, Point>>};
export function createRegistry(graph: CuratedGraph, viewport: {width: number; height: number}): Registry;
export function nextPath(path: string[], rootId: string, id: string): string[];
export function buildScene(registry: Registry, graph: CuratedGraph, path: string[], relationsFor: (id: string) => Relation[], otherBranches?: boolean): {nodes: SceneNode[]; edges: SceneEdge[]; width: number; height: number; focusedId: string; newIds: string[]; extraCount: number};
