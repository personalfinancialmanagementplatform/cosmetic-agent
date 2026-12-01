// Pure functions extracted from the real TSX page; no React/app/network imports.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";

const ts = createRequire(import.meta.url)("typescript");
const source = readFileSync(new URL("../app/knowledge-map/page.tsx", import.meta.url), "utf8");
const report = JSON.parse(readFileSync(new URL("../../cosmetic-agent/data/knowledge_audits/knowledge_neighborhood.json", import.meta.url), "utf8"));
const tree = ts.createSourceFile("page.tsx", source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const functions = new Set(["endpointId", "edgeSourceId", "edgeTargetId", "edgeLabel", "uniqueNodes", "seedNodes", "positionEdges", "validateGraph", "runQuery", "selectNode", "loadedGraphEdges", "finishModelRequest", "cancelExplanation", "cancelPendingRequests", "graphEmptyMessage", "applyLocalGraph"]);
const constants = new Set(["PUBLIC_EVIDENCE_STATUSES", "LOW_VALUE_NODE_NAME", "RELATION_LABELS", "DESKTOP_VISIBLE_NODES", "MOBILE_VISIBLE_NODES"]);
const declarations = [];
const found = new Set();
function visit(node) {
  if (ts.isFunctionDeclaration(node) && functions.has(node.name?.text)) {
    declarations.push(node.getText(tree)); found.add(node.name.text);
  }
  if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && constants.has(node.name.text)) {
    declarations.push(`const ${node.getText(tree)};`); found.add(node.name.text);
  }
  ts.forEachChild(node, visit);
}
visit(tree);
assert.equal(found.size, functions.size + constants.size);
const compiled = ts.transpileModule(declarations.join("\n"), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
globalThis.fetch = () => { throw Error("Network prohibited in neighborhood test"); };

function rig() {
  const calls = [], state = {};
  const gateContext = { exports: {}, AbortController };
  vm.createContext(gateContext);
  vm.runInContext(ts.transpileModule(readFileSync(new URL("../lib/knowledge-model-gate.ts", import.meta.url), "utf8"), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
  }).outputText, gateContext);
  const context = { AbortController, console,
    loading: false, explanationLoading: false, activeCategory: "all", viewerContext: null, demoMode: false,
    modelGateRef: { current: new gateContext.exports.KnowledgeModelGate() },
    abortRef: { current: null }, explanationAbortRef: { current: null }, requestIdRef: { current: 0 },
    didDragRef: { current: false }, API_ORIGIN: "https://fixture.invalid",
    withKnowledgeDeadline: async (signal, action) => action(signal),
    loadExplanation: (...args) => { calls.push({ explanation: args }); },
    requestFailure: () => { throw Error("Unexpected failure in fixture"); },
    friendlyError: error => { throw error; },
    fetch: async (url, options) => {
      calls.push({ url, body: JSON.parse(options.body) });
      return { ok: true, json: async () => report.representative_graphs.SkinConcern };
    },
  };
  for (const name of new Set(declarations.join("\n").match(/\bset[A-Z]\w+(?=\()/g))) {
    context[name] = value => { state[name] = value; };
  }
  vm.createContext(context);
  vm.runInContext(compiled, context, { timeout: 1000 });
  return { context, calls, state };
}

for (const [kind, graph] of Object.entries(report.representative_graphs)) {
  test(`snapshot ${kind}: accepted evidence, fixed visible budget, canonical endpoints`, () => {
    const { context } = rig();
    const validated = context.validateGraph(graph);
    for (const [width, limit] of [[1000, 8], [400, 5]]) {
      const nodes = context.seedNodes(validated, { width, height: 500 }, limit);
      const edges = context.positionEdges(validated, nodes);
      assert.equal(nodes[0].id, graph.center.id);
      assert.ok(nodes.length <= limit);
      assert.equal(new Set(nodes.map(node => node.id)).size, nodes.length);
      const nodeIds = new Set(nodes.map(node => node.id));
      for (const edge of edges) {
        assert.ok(nodeIds.has(edge.source.id) && nodeIds.has(edge.target.id));
        const original = graph.edges.find(item => item.id === edge.id);
        assert.equal(edge.source.id, original.source);
        assert.equal(edge.target.id, original.target);
        assert.equal(edge.label, original.relation_label);
        assert.ok(["verified", "official-regulatory"].includes(edge.evidenceStatus));
      }
    }
  });
}

test("frontend evidence gate removes unreviewed links and their orphan nodes", () => {
  const { context } = rig();
  const center = { id: "center", name: "center" };
  const graph = { center, nodes: [center, { id: "yes", name: "yes" }, { id: "no", name: "no" }], edges: [
    { id: "yes", source: "center", target: "yes", evidence_status: "official-regulatory" },
    { id: "no", source: "center", target: "no", evidence_status: "needs-review" },
  ] };
  const result = context.validateGraph(graph);
  assert.equal(result.edges.length, 1);
  assert.equal(result.edges[0].id, "yes");
  assert.equal(result.nodes.length, 2);
  assert.ok(!result.nodes.some(node => node.id === "no"));
});

test("multiple relations on one pair currently render only the first (documented UI limitation)", () => {
  const { context } = rig();
  const center = { id: "center", name: "center" }, other = { id: "other", name: "other" };
  const graph = { center, nodes: [center, other], edges: [
    { id: "a", source: "center", target: "other", relation: "RELATED_CONCERN" },
    { id: "b", source: "center", target: "other", relation: "REQUIRES_CAUTION" },
  ] };
  const result = context.positionEdges(graph, context.seedNodes(graph, { width: 1000, height: 500 }, 8));
  assert.equal(result.length, 1);
  assert.equal(result[0].id, "a");
});

test("each category tab sends a center category without filtering cross-category neighbors", async () => {
  const { context, calls } = rig();
  for (const category of ["all", "ingredient", "concern", "care", "drug"]) {
    context.activeCategory = category;
    await context.runQuery("same fixture query");
  }
  assert.equal(calls.length, 5);
  calls.forEach((call, index) => {
    assert.deepEqual(call.body, { query: "same fixture query", category: ["all", "ingredient", "concern", "care", "drug"][index], depth: 1, limit: 60, explain: false });
  });
});

test("clicking a node selects loaded data without model or neighborhood requests", () => {
  const { context, calls } = rig();
  context.selectNode("existing-node");
  assert.equal(calls.length, 0);
});

test("generic label-only nodes are omitted within the existing node budget", () => {
  const { context } = rig();
  const center = { id: "center", name: "center" };
  const result = context.uniqueNodes({ center, nodes: [center,
    { id: "label", name: "依產品標示使用" }, { id: "real", name: "真實節點" },
    { id: "real", name: "重複節點" }], edges: [] }, 8);
  assert.equal(result.length, 2);
  assert.equal(result[1].id, "real");
});


test("loaded relationship list retains multiple relations and nodes outside physics budget", () => {
  const { context } = rig();
  const center = { id: "center", name: "center", type: "Ingredient" };
  const nodes = [center, ...Array.from({ length: 12 }, (_, i) => ({ id: `n${i}`, name: `node ${i}`, type: "SkinConcern" }))];
  const edges = nodes.slice(1).map((node, i) => ({ id: `e${i}`, source: "center", target: node.id, relation: "RELATED_CONCERN" }));
  edges.push({ id: "warning", source: "center", target: "n0", relation: "REQUIRES_CAUTION" });
  const graph = { center, nodes, edges };
  const loaded = context.loadedGraphEdges(graph);
  assert.equal(loaded.length, 13);
  assert.equal(context.seedNodes(graph, { width: 1000, height: 500 }, 8).length, 8);
  assert.equal(context.seedNodes(graph, { width: 400, height: 500 }, 5).length, 5);
  const pages = Array.from({ length: Math.ceil(loaded.length / 6) }, (_, index) => loaded.slice(index * 6, (index + 1) * 6));
  assert.equal(pages.flat().length, edges.length);
  assert.ok(loaded.some(edge => edge.target.id === "n11"));
  assert.ok(loaded.some(edge => edge.id === "warning"));
});
