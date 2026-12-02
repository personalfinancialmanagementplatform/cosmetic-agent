// Real demo helper and checked-in bundle, executed with no app or network.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { createHash } from "node:crypto";
import test from "node:test";
import vm from "node:vm";
const ts = createRequire(import.meta.url)("typescript");
const source = readFileSync(new URL("../lib/knowledge-demo.ts", import.meta.url), "utf8");
const bundle = JSON.parse(readFileSync(new URL("../public/knowledge-demo/bundle.json", import.meta.url), "utf8"));
const context = { exports: {}, URL, require: path => {
  assert.equal(path, "../public/knowledge-demo/bundle.json"); return structuredClone(bundle);
}, fetch: () => { throw Error("Network prohibited"); } };
vm.createContext(context);
vm.runInContext(ts.transpileModule(source, { compilerOptions: {
  target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, esModuleInterop: true,
} }).outputText, context, { timeout: 1000 });
const api = context.exports;

test("demo is built from the cleaned v2 graph with verifiable source provenance", () => {
  const raw = readFileSync(new URL("../../cosmetic-agent/data/knowledge_graph/v2/knowledge_map.normalized.json", import.meta.url));
  const normalized = JSON.parse(raw);
  assert.equal(bundle.dataFormat, "2.0");
  assert.equal(bundle.normalizedHash, createHash("sha256").update(raw).digest("hex"));
  assert.equal(bundle.sourceHash, normalized.metadata.source_sha256);
  assert.equal(Object.keys(bundle.graphs).length, normalized.nodes.length);
  assert.ok(normalized.nodes.every(node => bundle.graphs[node.id].center.properties.review_status === node.review_status));
});

test("only explicit demo=1 enables demo; info states the pinned source", () => {
  assert.equal(api.isKnowledgeDemoUrl("https://www.blinkai.tw/knowledge-map?demo=1"), true);
  for (const path of ["/knowledge-map", "/knowledge-map?demo=0", "/knowledge-map?preview=1"]) assert.equal(api.isKnowledgeDemoUrl(path), false);
  assert.match(api.getKnowledgeDemoInfo().sourceHash, /^[a-f0-9]{64}$/);
  assert.equal(api.getKnowledgeDemoInfo().scenes.length, 3);
});
test("all three scene centers have usable public relations", () => {
  for (const scene of api.getKnowledgeDemoInfo().scenes) {
    const result = api.resolveKnowledgeDemo(scene.query);
    assert.equal(result.ok, true, scene.query);
    assert.ok(result.graph.edges.length >= 2);
  }
});
test("aliases normalize case/spacing without interpreting natural-language questions", () => {
  assert.equal(api.resolveKnowledgeDemo("  bHa ", "ingredient").graph.center.id, "ingredient_salicylic_acid_curated");
  assert.equal(api.resolveKnowledgeDemo("內包粉刺", "concern").graph.center.id, "concern_closed_comedones");
  assert.equal(api.resolveKnowledgeDemo("BHA可以治療我的皮膚嗎").ok, false);
});
test("category constrains center while preserving cross-category neighbors", () => {
  const result = api.resolveKnowledgeDemo("水楊酸", "ingredient");
  assert.equal(result.ok, true);
  assert.ok(result.graph.nodes.some(node => node.type === "SafetyWarning"));
  assert.equal(api.resolveKnowledgeDemo("水楊酸", "drug").code, "knowledge_category_mismatch");
  assert.equal(api.resolveKnowledgeDemo("A 酸", "care").code, "knowledge_category_mismatch");
});
test("ambiguous drug alias is not silently resolved to an arbitrary drug", () => {
  const all = api.resolveKnowledgeDemo("A 酸");
  assert.equal(all.graph.center.type, "AliasTerm");
  assert.ok(all.graph.resolution.candidate_entities.length > 1);
  const drugs = api.resolveKnowledgeDemo("A 酸", "drug");
  assert.equal(drugs.code, "knowledge_demo_ambiguous");
  assert.ok(drugs.suggestions.length > 1);
});
test("all 65 centers are bounded, have complete endpoints and direct public evidence", () => {
  assert.equal(Object.keys(bundle.graphs).length, 65);
  for (const entity of bundle.entities) {
    const graph = api.getKnowledgeDemoNode(entity.id);
    const ids = new Set(graph.nodes.map(node => node.id));
    assert.ok(ids.has(entity.id));
    assert.ok(graph.edges.length <= 30);
    for (const edge of graph.edges) {
      assert.ok(ids.has(edge.source) && ids.has(edge.target));
      assert.ok(edge.source === entity.id || edge.target === entity.id);
      assert.ok(["verified", "official-regulatory"].includes(edge.evidence_status));
      assert.ok(edge.source_ids.length && edge.source_locator && edge.reviewed_at);
    }
  }
});
test("explicit ID navigation never guesses names and never mutates the bundle", () => {
  const graph = api.getKnowledgeDemoNode("need_hydration");
  graph.center.name = "changed";
  assert.notEqual(api.getKnowledgeDemoNode("need_hydration").center.name, "changed");
  for (const id of ["__proto__", "constructor", "不存在"]) assert.equal(api.getKnowledgeDemoNode(id), null);
});
test("local summaries identify their origin and cite only local graph entities", () => {
  for (const scene of api.getKnowledgeDemoInfo().scenes) {
    const graph = api.resolveKnowledgeDemo(scene.query).graph;
    const summary = api.getKnowledgeDemoSummary(graph.center.id);
    assert.equal(summary.provider, "bundled-snapshot"); assert.equal(summary.model, null);
    assert.ok(summary.explanation.includes("未呼叫語言模型"));
    assert.deepEqual(Array.from(summary.citations.edge_ids), Array.from(graph.edges, edge => edge.id));
  }
});
test("pending enrichment is not silently promoted into public demo data", () => {
  assert.equal(api.getKnowledgeDemoNode("symptom_visible_flaking"), null);
  assert.equal(api.getKnowledgeDemoNode("symptom_skin_itching"), null);
  const summary = api.getKnowledgeDemoSummary("warning_retinol_dryness_irritation");
  assert.equal(summary.citations.edge_ids.length, 0);
  assert.ok(summary.explanation.includes("沒有符合公開證據規則"));
});

test("reconciled source links are public HTTPS and unresolved records never fabricate URLs", () => {
  const links = api.getKnowledgeDemoSourceLinks(["aad_dry_skin_care", "aad_pick_moisturizer_2026", "aad_dry_skin_care"]);
  assert.equal(links.length, 2);
  for (const link of links) assert.equal(new URL(link.url).hostname, "www.aad.org");
  assert.equal(api.getKnowledgeDemoSourceLinks(["tfda_acne_medicines_2026", "__proto__", "unknown"]).length, 0);
  assert.equal(bundle.unresolvedSourceIds.length, 1);
  const [entry] = api.getKnowledgeDemoSourceLinks(["tfda_drug_licenses_36"]);
  assert.equal(entry.url, "https://data.gov.tw/dataset/9122");
  assert.match(entry.title, /單筆狀態尚未核實/);
  assert.equal(bundle.regulatoryVerification.individualRecordsVerified, false);
  assert.equal(bundle.regulatoryVerification.unverifiedNodeIds.length, 4);
});

test("evidence holds remain visible while their claims and draft care edge stay out of public summaries", () => {
  assert.equal(api.getKnowledgeDemoInfo().evidenceHolds.edgeCount, 2);
  const held = new Set(api.getKnowledgeDemoInfo().evidenceHolds.edgeIds);
  for (const graph of Object.values(bundle.graphs)) {
    assert.ok(graph.edges.every(edge => !held.has(edge.id)));
    assert.ok(graph.edges.every(edge => edge.id !== "concern_seborrheic_dermatitis-relevant_to_care-care_gentle_fragrance_free_cleansing"));
  }
  const summary = api.getKnowledgeDemoSummary("function_support_surface_skin_renewal");
  assert.equal(summary.citations.edge_ids.length, 0);
  assert.ok(summary.explanation.includes("沒有符合公開證據規則"));
  assert.ok(!summary.explanation.includes("加快表層肌膚細胞更新"));
  assert.equal(api.getKnowledgeDemoNode("function_support_surface_skin_renewal").center.description, "");
});
