import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";

const ts = createRequire(import.meta.url)("typescript");
const read = path => readFileSync(new URL("../" + path, import.meta.url), "utf8");
const compile = source => ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
const page = read("app/knowledge-map/page.tsx");
const tree = ts.createSourceFile("page.tsx", page, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const names = new Set(["runQuery", "loadExplanation", "changeCategory", "selectNode", "selectEdge", "closeSelection", "requestFailure", "friendlyError", "KnowledgeMapRequestError", "finishModelRequest", "cancelExplanation", "cancelPendingRequests", "confirmPreviousFinished", "expandNode", "graphEmptyMessage", "applyLocalGraph"]);
const definitions = [];
function visit(node) {
  if ((ts.isFunctionDeclaration(node) || ts.isClassDeclaration(node)) && names.has(node.name?.text)) definitions.push(node.getText(tree));
  ts.forEachChild(node, visit);
}
visit(tree);
assert.equal(definitions.length, names.size);
globalThis.fetch = () => { throw new Error("Network prohibited in knowledge UI regression"); };
const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };
const deferred = () => { let resolve, reject; const promise = new Promise((yes, no) => { resolve = yes; reject = no; }); return { promise, resolve, reject }; };
const graph = name => ({ center: { id: name, name }, nodes: [], edges: [{ id: "edge" }] });
const response = (body, status = 200) => ({ ok: status >= 200 && status < 300, status, json: async () => body });

function clock() {
  let id = 0;
  const timers = new Map();
  return {
    timers,
    setTimeout(callback, delay) { const key = ++id; timers.set(key, { callback, delay }); return key; },
    clearTimeout(key) { timers.delete(key); },
    async expire() {
      const pending = [...timers.entries()];
      for (const [key, task] of pending) { timers.delete(key); task.callback(); }
      await flush();
    },
  };
}

function rig(fetcher = async () => response(graph("B"))) {
  const timer = clock();
  const helper = { exports: {}, AbortController, DOMException, Error, RangeError,
    setTimeout: timer.setTimeout, clearTimeout: timer.clearTimeout };
  vm.createContext(helper);
  vm.runInContext(compile(read("lib/knowledge-request-deadline.ts")), helper);
  vm.runInContext(compile(read("lib/knowledge-model-gate.ts")), helper);
  const state = { graph: graph("A"), loading: false, error: "", explanation: "old explanation", explanationLoading: false };
  const calls = [], changes = [];
  const context = {
    ...helper.exports, AbortController, Error, DOMException,
    API_ORIGIN: "https://fixture.invalid", viewerContext: null, activeCategory: "all", demoMode: false,
    modelGateRef: { current: new helper.exports.KnowledgeModelGate() },
    abortRef: { current: null }, explanationAbortRef: { current: null }, requestIdRef: { current: 0 },
    didDragRef: { current: false },
    validateGraph(value) { if (!value?.center) throw Error("invalid graph"); return value; },
    fetch: (...args) => { calls.push(args); return fetcher(...args); },
  };
  Object.defineProperty(context, "loading", { get: () => state.loading });
  Object.defineProperty(context, "explanationLoading", { get: () => state.explanationLoading });
  for (const setter of new Set(definitions.join("\n").match(/\bset[A-Z]\w+(?=\()/g))) {
    context[setter] = value => {
      const key = setter[3].toLowerCase() + setter.slice(4);
      state[key] = value; changes.push([key, value]);
    };
  }
  vm.createContext(context);
  vm.runInContext(compile(definitions.join("\n")), context);
  return { state, calls, changes, context, timer, helper: helper.exports };
}

test("successful replacement keeps old graph only during loading, clears selection and deadline", async () => {
  const pending = deferred(), r = rig(() => pending.promise);
  const work = r.context.runQuery("B"); await flush();
  assert.equal(r.state.graph.center.name, "A");
  assert.equal(r.state.loading, true);
  assert.equal([...r.timer.timers.values()][0].delay, 45_000);
  pending.resolve(response(graph("B"))); await work;
  assert.equal(r.state.graph.center.name, "B");
  assert.equal(r.state.selectedId, null);
  assert.equal(r.state.loading, false);
  assert.equal(r.timer.timers.size, 0);
  assert.equal(r.calls.length, 1);
});

test("failed new search clears previous graph and presents failure", async () => {
  const r = rig(async () => { throw Error("offline mock"); });
  await r.context.runQuery("B");
  assert.equal(r.state.graph, null);
  assert.equal(r.state.loading, false);
  assert.ok(r.state.error);
  assert.equal(r.calls.length, 1);
});

test("header deadline aborts one transport without retrying", async () => {
  const r = rig(() => new Promise(() => {}));
  const work = r.context.runQuery("B"); await flush();
  const signal = r.calls[0][1].signal;
  await r.timer.expire(); await work;
  assert.equal(signal.aborted, true);
  assert.equal(r.state.graph, null);
  assert.equal(r.state.errorStatus, 504);
  assert.match(r.state.error, /逾時/);
  assert.equal(r.state.loading, false);
  assert.equal(r.calls.length, 1);
  assert.equal(r.timer.timers.size, 0);
});

test("successful JSON body shares the original query deadline", async () => {
  const r = rig(async () => ({ ok: true, status: 200, json: () => new Promise(() => {}) }));
  const work = r.context.runQuery("B"); await flush();
  await r.timer.expire(); await work;
  assert.equal(r.state.errorCode, "knowledge_query_timeout");
  assert.equal(r.state.loading, false);
  assert.equal(r.calls.length, 1);
});

test("failed HTTP response body shares the same deadline", async () => {
  const r = rig(async () => ({ ok: false, status: 503, json: () => new Promise(() => {}) }));
  const work = r.context.runQuery("B"); await flush();
  await r.timer.expire(); await work;
  assert.equal(r.state.errorStatus, 504);
  assert.equal(r.state.loading, false);
  assert.equal(r.state.graph, null);
});

test("new query and explanation are blocked while an earlier model request is pending", async () => {
  const pending = deferred(), r = rig(() => pending.promise);
  const first = r.context.runQuery("B"); await flush();
  await r.context.runQuery("C"); await r.context.loadExplanation("C");
  assert.equal(r.calls.length, 1);
  assert.equal(r.calls[0][1].signal.aborted, false);
  pending.resolve(response(graph("B"))); await first;
  assert.equal(r.state.graph.center.name, "B");
});

test("category change prevents a late old graph from repopulating", async () => {
  const late = deferred(), r = rig(() => late.promise);
  const work = r.context.runQuery("B"); await flush();
  r.context.changeCategory("ingredient"); await work;
  late.resolve(response(graph("B"))); await flush();
  assert.equal(r.state.graph, null);
  assert.equal(r.state.loading, false);
  assert.equal(r.state.activeCategory, "ingredient");
});

test("empty search cancels pending work and does not leave an old graph", async () => {
  const r = rig(() => new Promise(() => {}));
  const work = r.context.runQuery("B"); await flush();
  await r.context.runQuery("   "); await work;
  assert.equal(r.state.graph, null);
  assert.equal(r.state.loading, false);
  assert.equal(r.state.errorCode, "knowledge_query_empty");
  assert.equal(r.calls.length, 1);
});

test("explanation timeout clears loading, old text and sections", async () => {
  const r = rig(async () => ({ ok: true, status: 200, json: () => new Promise(() => {}) }));
  const work = r.context.loadExplanation("node"); await flush();
  assert.equal(r.state.explanation, "");
  await r.timer.expire(); await work;
  assert.equal(r.state.explanationLoading, false);
  assert.match(r.state.explanation, /逾時/);
  assert.equal(r.state.explanationSections.length, 0);
  assert.equal(r.calls.length, 1);
});

test("explanation network failure has a visible error instead of blank content", async () => {
  const r = rig(async () => { throw Error("controlled failure"); });
  await r.context.loadExplanation("node");
  assert.match(r.state.explanation, /無法取得/);
  assert.equal(r.state.explanationLoading, false);
});

test("cancelled explanation requires manual release and its late failure cannot replace a new result", async () => {
  const old = deferred(); let count = 0;
  const r = rig(() => ++count === 1 ? old.promise : Promise.resolve(response({ explanation: "new node answer", sections: [] })));
  const first = r.context.loadExplanation("old"); await flush();
  r.context.closeSelection(); await first;
  assert.equal(r.state.modelUncertain, true);
  await r.context.loadExplanation("new"); assert.equal(r.calls.length, 1);
  r.context.confirmPreviousFinished(); assert.equal(r.calls.length, 1);
  await r.context.loadExplanation("new");
  old.reject(Error("old failure")); await flush();
  assert.equal(r.state.explanation, "new node answer");
  assert.equal(r.state.explanationLoading, false);
});

test("aborting on unmount produces no late UI changes", async () => {
  const late = deferred(), r = rig(() => late.promise);
  const work = r.context.runQuery("B"); await flush();
  r.context.abortRef.current.abort();
  const count = r.changes.length;
  await work; late.resolve(response(graph("B"))); await flush();
  assert.equal(r.changes.length, count);
  assert.equal(r.timer.timers.size, 0);
});

test("old graph nodes cannot trigger explanation while replacement loads", async () => {
  const r = rig(); r.state.loading = true;
  r.context.selectNode("old"); r.context.selectEdge("old-edge"); await flush();
  assert.equal(r.calls.length, 0);
  assert.match(page, /key=\{node\.id\}\s*type="button"\s*disabled=\{loading \|\| explanationLoading\}/);
});

test("zero relations remain a valid new graph with a data gap notice", async () => {
  const r = rig(async () => response({ ...graph("B"), edges: [] }));
  await r.context.runQuery("B");
  assert.equal(r.state.graph.center.name, "B");
  assert.equal(r.state.errorCode, "knowledge_relation_not_indexed");
  assert.equal(r.state.errorStatus, 0);
});

test("pre-aborted helper never invokes operation or schedules a deadline", async () => {
  const r = rig(), caller = new AbortController(); caller.abort();
  let calls = 0;
  await assert.rejects(r.helper.withKnowledgeDeadline(caller.signal, async () => { calls++; }), { name: "AbortError" });
  assert.equal(calls, 0);
  assert.equal(r.timer.timers.size, 0);
});


test("node selection shows loaded data without requesting an explanation", async () => {
  const r = rig();
  r.context.selectNode("existing"); await flush();
  assert.equal(r.state.selectedId, "existing");
  assert.equal(r.calls.length, 0);
});

test("explanation double-click and concurrent query cannot add a second request", async () => {
  const pending = deferred(), r = rig(() => pending.promise);
  const first = r.context.loadExplanation("node"); await flush();
  await r.context.loadExplanation("node"); await r.context.runQuery("query");
  assert.equal(r.calls.length, 1);
  pending.resolve(response({ explanation: "fixture summary" })); await first;
});

test("timeout holds model admission until explicit release; late completion cannot unlock a new epoch", async () => {
  const old = deferred(), latest = deferred(); let count = 0;
  const r = rig(() => ++count === 1 ? old.promise : latest.promise);
  const first = r.context.runQuery("old"); await flush();
  await r.timer.expire(); await first;
  assert.equal(r.state.modelUncertain, true);
  await r.context.runQuery("blocked"); assert.equal(r.calls.length, 1);
  r.context.confirmPreviousFinished(); assert.equal(r.calls.length, 1);
  const second = r.context.runQuery("new"); await flush();
  const active = r.context.modelGateRef.current.active;
  old.resolve(response(graph("old"))); await flush();
  assert.equal(r.context.modelGateRef.current.active, active);
  await r.context.loadExplanation("blocked"); assert.equal(r.calls.length, 2);
  latest.resolve(response(graph("new"))); await second;
  assert.equal(r.state.graph.center.name, "new");
});

test("server busy blocks further model requests without automatic retry", async () => {
  const r = rig(async () => response({ detail: { code: "knowledge_explanation_busy" } }, 503));
  await r.context.loadExplanation("node");
  assert.equal(r.state.modelUncertain, true);
  await r.context.runQuery("blocked"); assert.equal(r.calls.length, 1);
});

test("category is sent to backend and category mismatch does not retain an old graph", async () => {
  const r = rig(async () => response({ detail: { code: "knowledge_category_mismatch" } }, 422));
  r.context.activeCategory = "ingredient";
  await r.context.runQuery("concern");
  assert.equal(JSON.parse(r.calls[0][1].body).category, "ingredient");
  assert.equal(r.state.graph, null);
  assert.match(r.state.error, /分類/);
  assert.equal(r.state.modelUncertain, false);
});

test("ID expansion bypasses model admission and switches center category to all", async () => {
  const r = rig(); r.context.modelGateRef.current.uncertain = true;
  await r.context.expandNode("known/id");
  assert.equal(r.calls.length, 1);
  assert.equal(r.calls[0][0], "https://fixture.invalid/api/knowledge/nodes/known%2Fid?limit=30");
  assert.equal(r.calls[0][1].body, undefined);
  assert.equal(r.state.activeCategory, "all");
  assert.equal(r.state.modelUncertain, true);
  assert.equal(r.state.graph.center.name, "B");
});

test("new expansion cancels only the earlier bounded read and ignores its late graph", async () => {
  const old = deferred(), next = deferred(); let count = 0;
  const r = rig(() => ++count === 1 ? old.promise : next.promise);
  const first = r.context.expandNode("old"); await flush();
  const second = r.context.expandNode("next"); await flush(); await first;
  next.resolve(response(graph("next"))); await second;
  old.resolve(response(graph("old"))); await flush();
  assert.equal(r.state.graph.center.name, "next");
  assert.equal(r.state.modelUncertain, false);
});

test("expansion stalled body uses one deadline and clears stale graph without a model hold", async () => {
  const r = rig(async () => ({ ok: true, json: () => new Promise(() => {}) }));
  const work = r.context.expandNode("node"); await flush();
  await r.timer.expire(); await work;
  assert.equal(r.state.graph, null);
  assert.equal(r.state.loading, false);
  assert.equal(r.calls.length, 1);
  assert.equal(r.context.modelGateRef.current.uncertain, false);
});

test("pure model gate ignores completion from a detached controller", () => {
  const r = rig(), gate = new r.helper.KnowledgeModelGate();
  const old = new AbortController(), current = new AbortController();
  assert.equal(gate.acquire(old), true);
  gate.cancel(); assert.equal(gate.uncertain, true);
  gate.confirmFinished(); assert.equal(gate.acquire(current), true);
  gate.finish(old, false);
  assert.equal(gate.active, current);
  assert.equal(gate.acquire(new AbortController()), false);
});

for (const status of [408, 429, 500, 502, 503, 504, 524]) {
  for (const operation of ["runQuery", "loadExplanation"]) {
    test(`upstream uncertain HTTP ${status} in ${operation} holds admission without retry`, async () => {
      const r = rig(async () => response({ detail: { code: "gateway_failure" } }, status));
      await r.context[operation]("node");
      assert.equal(r.state.modelUncertain, true);
      assert.equal(r.state.loading, false);
      assert.equal(r.state.explanationLoading, false);
      await r.context.runQuery("blocked");
      await r.context.loadExplanation("blocked");
      assert.equal(r.calls.length, 1);
      r.context.confirmPreviousFinished();
      assert.equal(r.state.modelUncertain, false);
      assert.equal(r.calls.length, 1);
    });
  }
}
