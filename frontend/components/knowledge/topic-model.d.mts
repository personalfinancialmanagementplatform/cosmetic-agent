export type GraphNode = { id: string; label: string; type: string; description: string; source_ids: string[] };
export type GraphEdge = { id: string; source: string; target: string; relation: string; label: string; source_ids: string[] };
export type TopicGraph = { topic_id: string; nodes: GraphNode[]; edges: GraphEdge[]; sources: {id: string; publisher: string; title: string; url: string}[] };
type Point = {x: number; y: number};
type Branch = {id: string; category: string; label: string; towardCenter: boolean};
type Positioned = Point & {id: string; width: number; height: number};
export const coreBranches: Branch[];
export function createOverviewLayout(width: number): { width: number; height: number; center: Positioned; nodes: (Positioned & Branch)[]; edges: {id: string; source: Point; target: Point; label: string; labelX: number; labelY: number}[] };
export function relatedEdges(graph: TopicGraph, branchId: string, limit?: number): GraphEdge[];
