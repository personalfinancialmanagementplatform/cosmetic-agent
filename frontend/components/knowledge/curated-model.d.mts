export type CuratedNode = {
  id: string; name: string; type: string; description?: string;
  properties?: Record<string, unknown>;
  personalization?: {level?: "priority" | "caution"; reason?: string; matched_context?: string[]};
};
export type CuratedEdge = {
  id: string; source: string; target: string; relation: string; relation_label: string;
  evidence_status: string; source_ids: string[];
};
export type CuratedGraph = {
  center: CuratedNode; nodes: CuratedNode[]; edges: CuratedEdge[];
  resolution: {query: string; strategy: string; interpreted_query: string; input_was_rewritten: boolean; query_mode: "single"};
};
export type CuratedSource = {id: string; publisher: string; title: string; url: string};
type Topic = {
  topic_id: string;
  nodes: {id: string; label: string; type: string; description: string; source_ids: string[]}[];
  edges: {id: string; source: string; target: string; relation: string; label: string; source_ids: string[]}[];
  sources: CuratedSource[];
};
export function createCuratedModel(topic: Topic): {
  query(text: string, category?: string): CuratedGraph | null;
  suggestions(category: string): string[];
  node(id: string): CuratedNode | null;
  relations(id: string): (CuratedEdge & {sourceNode: CuratedNode; targetNode: CuratedNode})[];
  sources(nodeId: string, edgeId?: string): CuratedSource[];
};
