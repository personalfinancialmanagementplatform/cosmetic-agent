// Exercise actual page functions and the profile effect with local-only doubles.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";

const ts = createRequire(import.meta.url)("typescript");
const page = readFileSync(new URL("../app/knowledge-map/page.tsx", import.meta.url), "utf8");
const tree = ts.createSourceFile("page.tsx", page, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const names = new Set(["runQuery", "loadExplanation", "expandNode", "applyLocalGraph", "cancelPendingRequests", "cancelExplanation", "graphEmptyMessage", "friendlyError"]);
const definitions = [];
let profileEffect;
function visit(node) {
  if (ts.isFunctionDeclaration(node) && names.has(node.name?.text)) definitions.push(node.getText(tree));
  if (ts.isCallExpression(node) && node.expression.getText(tree) === "useEffect"
      && node.arguments[0]?.getText(tree).includes("const profileRequest")) profileEffect = node.arguments[0].getText(tree);
  ts.forEachChild(node, visit);
}
visit(tree);
assert.equal(definitions.length, names.size);
assert.ok(profileEffect);
const compile = source => ts.transpileModule(source, { compilerOptions: {
  target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS,
} }).outputText;
const localGraph = { center: { id: "local", name: "local fixture" }, nodes: [], edges: [{ id: "e" }] };

function rig(mode = true) {
  let requests = 0;
  const state = {}, calls = [];
  const context = { demoMode: mode, activeCategory: "ingredient", viewerContext: null, loading: false,
    explanationAbortRef: { current: null }, abortRef: { current: null }, requestIdRef: { current: 0 },
    modelGateRef: { current: { active: null, uncertain: false, cancel() {} } },
    fetch: () => { requests++; throw Error("Demo must not fetch"); },
    getCurrentSkinReport: () => { requests++; throw Error("Demo must not read profile records"); },
    validateGraph: value => { calls.push(["validate", value.center.id]); return value; },
    resolveKnowledgeDemo: (query, category) => { calls.push(["resolve", query, category]); return { ok: true, graph: localGraph }; },
    getKnowledgeDemoNode: id => { calls.push(["node", id]); return localGraph; },
    getKnowledgeDemoSummary: id => { calls.push(["summary", id]); return { explanation: "local source summary", sections: [] }; },
  };
  for (const setter of new Set(definitions.join("\n").match(/\bset[A-Z]\w+(?=\()/g))) context[setter] = value => { state[setter] = value; };
  vm.createContext(context);
  vm.runInContext(compile(definitions.join("\n") + `\nconst profileEffect = ${profileEffect};`), context);
  return { context, calls, state, requests: () => requests, profile: () => vm.runInContext("profileEffect()", context) };
}

test("pending URL mode cannot fetch profile, records, query, expansion or explanation", async () => {
  const r = rig(null); r.profile();
  await r.context.runQuery("query"); await r.context.expandNode("node"); await r.context.loadExplanation("node");
  assert.equal(r.requests(), 0); assert.equal(r.calls.length, 0);
});

test("demo profile effect exits before either personal-data request", () => {
  const r = rig(true); r.profile(); assert.equal(r.requests(), 0);
});

test("demo query resolves locally with category and still uses response validation", async () => {
  const r = rig(); await r.context.runQuery("fixture alias");
  assert.deepEqual(r.calls, [["resolve", "fixture alias", "ingredient"], ["validate", "local"]]);
  assert.equal(r.state.setGraph.center.id, "local"); assert.equal(r.requests(), 0);
});

test("demo node expansion uses ID only and resets category to all", async () => {
  const r = rig(); await r.context.expandNode("immutable-id");
  assert.deepEqual(r.calls, [["node", "immutable-id"], ["validate", "local"]]);
  assert.equal(r.state.setActiveCategory, "all"); assert.equal(r.requests(), 0);
});

test("demo summary is local and missing nodes are handled without a model fallback", async () => {
  const r = rig(); await r.context.loadExplanation("local");
  assert.equal(r.state.setExplanation, "local source summary");
  r.context.getKnowledgeDemoSummary = () => null;
  await r.context.loadExplanation("missing");
  assert.match(r.state.setExplanation, /未收錄/); assert.equal(r.requests(), 0);
});

test("ambiguous demo query clears the previous graph and asks for an explicit name", async () => {
  const r = rig(); r.context.resolveKnowledgeDemo = () => ({ ok: false, code: "knowledge_demo_ambiguous", suggestions: ["one", "two"] });
  await r.context.runQuery("ambiguous");
  assert.equal(r.state.setGraph, null); assert.match(r.state.setError, /多個節點/);
  assert.equal(r.state.setErrorSuggestions.length, 2); assert.equal(r.requests(), 0);
});

test("unknown demo query suggests scenes without falsely claiming ambiguity", async () => {
  const r = rig(); r.context.resolveKnowledgeDemo = () => ({ ok: false, code: "knowledge_demo_not_indexed", suggestions: ["scene"] });
  await r.context.runQuery("unknown");
  assert.equal(r.state.setGraph, null); assert.match(r.state.setError, /僅搜尋已收錄/);
  assert.doesNotMatch(r.state.setError, /多個節點/); assert.equal(r.requests(), 0);
});

test("selected demo edge exposes catalog source links safely and preserves text when URLs are absent", () => {
  let evidence;
  function find(node) {
    if (ts.isJsxElement(node) && node.openingElement.attributes.properties.some(attribute =>
      ts.isJsxAttribute(attribute) && attribute.name.getText(tree) === "className"
      && attribute.initializer?.getText(tree) === "{styles.evidenceDetail}")) evidence = node.getText(tree);
    ts.forEachChild(node, find);
  }
  find(tree); assert.ok(evidence);
  const code = ts.transpileModule(`const result = (${evidence});`, { compilerOptions: {
    target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.React,
  } }).outputText;
  function render(demoMode, links) {
    const calls = [];
    const context = {
      demoMode, styles: { evidenceDetail: "evidence" },
      selectedEdge: { sourceIds: ["reviewed-source"], evidenceReference: "Original reference", sourceLocator: "Original locator", reviewedAt: "2026-12-01" },
      getKnowledgeDemoSourceLinks: ids => { calls.push(ids); return links; },
      React: { createElement: (type, props, ...children) => ({ type, props, children }) },
    };
    vm.createContext(context); vm.runInContext(code, context);
    return { calls, result: vm.runInContext("result", context) };
  }
  const linked = render(true, [{ id: "reviewed-source", title: "Reviewed original", url: "https://source.invalid/original" }]);
  assert.deepEqual(linked.calls, [["reviewed-source"]]);
  const anchor = linked.result.children.flat().find(child => child?.type === "a");
  assert.equal(anchor.props.href, "https://source.invalid/original");
  assert.equal(anchor.props.target, "_blank");
  assert.equal(anchor.props.rel, "noopener noreferrer");
  const multiple = render(true, [
    { id: "shared-source-id", title: "One", url: "https://source.invalid/one" },
    { id: "shared-source-id", title: "Two", url: "https://source.invalid/two" },
  ]).result.children.flat().filter(child => child?.type === "a");
  assert.equal(multiple.length, 2);
  assert.equal(new Set(multiple.map(child => child.props.key)).size, 2);
  for (const output of [render(true, []), render(false, [{ id: "unused", title: "unused", url: "https://source.invalid/unused" }])]) {
    assert.ok(!output.result.children.flat().some(child => child?.type === "a"));
    assert.match(JSON.stringify(output.result), /Original reference/);
    assert.match(JSON.stringify(output.result), /Original locator/);
  }
  assert.equal(render(false, []).calls.length, 0);
});
