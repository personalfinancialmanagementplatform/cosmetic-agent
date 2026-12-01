import bundle from "../public/knowledge-demo/bundle.json";

type Category = "all" | "ingredient" | "concern" | "care" | "drug";
type DemoNode = { id: string; name: string; type: string; description?: string; properties?: Record<string, unknown> };
type DemoEdge = { id: string; source: string; target: string; relation: string; relation_label: string;
  display_label_zh?: string; evidence_status: string; source_ids?: string[];
  source_locator?: string; reviewed_at?: string; evidence_reference?: string };
export type KnowledgeDemoGraph = { center: DemoNode; nodes: DemoNode[]; edges: DemoEdge[];
  expansion?: { empty_reason: "no_reviewed_relations" | null };
  resolution?: { query: string; strategy: string; candidate_entities?: DemoNode[] } };

const graphs = bundle.graphs as unknown as Record<string, KnowledgeDemoGraph>;
const categoryTypes: Record<Category, ReadonlySet<string>> = {
  all: new Set(), ingredient: new Set(["Ingredient", "IngredientCategory"]),
  concern: new Set(["SkinConcern", "Concern", "Symptom", "ConcernCategory"]),
  care: new Set(["CareNeed", "Care", "Function"]),
  drug: new Set(["Drug", "Medication", "DrugActiveIngredient", "DrugProduct", "DrugClass", "ApprovedIndication"]),
};
const key = (value: string) => value.normalize("NFKC").toLocaleLowerCase().replace(/[\s\p{P}\p{S}]/gu, "");
const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

export function isKnowledgeDemoUrl(href: string): boolean {
  try { return new URL(href, "https://demo.invalid").searchParams.get("demo") === "1"; }
  catch { return false; }
}

export function getKnowledgeDemoInfo() {
  return clone({ version: bundle.version, sourceDate: bundle.sourceDate, sourceHash: bundle.sourceHash,
    scenes: bundle.scenes, evidenceHolds: bundle.evidenceHolds });
}

export function getKnowledgeDemoSourceLinks(sourceIds: string[]): Array<{ id: string; title: string; url: string }> {
  const catalog = bundle.sources as Record<string, { references: Array<{ title: string; url: string }> }>;
  const seen = new Set<string>();
  return sourceIds.flatMap(id => {
    if (!Object.hasOwn(catalog, id)) return [];
    return catalog[id].references.flatMap(reference => {
      try {
        const url = new URL(reference.url);
        if (url.protocol !== "https:" || url.username || url.password || seen.has(url.href)) return [];
        seen.add(url.href);
        return [{ id, title: reference.title || url.hostname, url: url.href }];
      } catch { return []; }
    });
  });
}

export function getKnowledgeDemoNode(nodeId: string): KnowledgeDemoGraph | null {
  return Object.hasOwn(graphs, nodeId) ? clone(graphs[nodeId]) : null;
}

export function resolveKnowledgeDemo(query: string, category: Category = "all"):
  { ok: true; graph: KnowledgeDemoGraph } | { ok: false; code: string; suggestions: string[] } {
  const queryKey = key(query);
  if (!queryKey) return { ok: false, code: "knowledge_query_empty", suggestions: [] };
  const matches = bundle.entities.filter(entity => entity.aliases.some(alias => key(alias) === queryKey));
  const allowed = categoryTypes[category];
  const typed: DemoNode[] = matches.filter(entity => category === "all" || allowed?.has(entity.type));
  // An explicit ambiguous alias is a center whose MAY_REFER_TO edges show all
  // known candidates. It is never silently replaced by the first drug result.
  const aliases = matches.filter(entity => entity.type === "AliasTerm");
  if (aliases.length === 1 && category === "all") {
    const graph = getKnowledgeDemoNode(aliases[0].id)!;
    graph.resolution = { query, strategy: "demo-explicit-ambiguity", candidate_entities: graph.nodes.filter(node => node.id !== graph.center.id) };
    return { ok: true, graph };
  }
  if (category !== "all") {
    for (const alias of aliases) {
      for (const node of getKnowledgeDemoNode(alias.id)?.nodes ?? []) {
        if (allowed?.has(node.type) && !typed.some(existing => existing.id === node.id)) typed.push(node);
      }
    }
  }
  if (typed.length === 1) {
    const graph = getKnowledgeDemoNode(typed[0].id)!;
    graph.resolution = { query, strategy: "demo-exact-alias" };
    return { ok: true, graph };
  }
  if (typed.length > 1) {
    const candidates = [...new Set(typed.map(entity => entity.name))];
    return { ok: false, code: "knowledge_demo_ambiguous", suggestions: candidates.slice(0, 6) };
  }
  return { ok: false, code: matches.length ? "knowledge_category_mismatch" : "knowledge_demo_not_indexed",
    suggestions: matches.length ? matches.map(entity => entity.name).slice(0, 6) : bundle.scenes.map(scene => scene.query) };
}

export function getKnowledgeDemoSummary(nodeId: string) {
  const graph = getKnowledgeDemoNode(nodeId);
  if (!graph) return null;
  const sections = graph.edges.length ? [
    { title: "資料摘要", content: graph.center.description || graph.center.name },
    { title: "已收錄關聯", content: graph.edges.slice(0, 4).map(edge => {
      const neighborId = edge.source === nodeId ? edge.target : edge.source;
      return `${edge.display_label_zh || edge.relation_label}：${graph.nodes.find(node => node.id === neighborId)?.name || neighborId}`;
    }).join("；") },
    { title: "來源說明", content: "固定圖譜資料摘要，未呼叫語言模型；關聯不是個人診斷。" },
  ] : [{ title: "資料待補", content: `${graph.center.name}目前沒有符合公開證據規則的關係。` }];
  return { explanation: sections.map(section => `${section.title}｜${section.content}`).join("\n"), sections,
    provider: "bundled-snapshot" as const, model: null, fallback: true,
    citations: { node_ids: graph.nodes.map(node => node.id), edge_ids: graph.edges.map(edge => edge.id),
      source_ids: [...new Set(graph.edges.flatMap(edge => edge.source_ids || []))] } };
}
