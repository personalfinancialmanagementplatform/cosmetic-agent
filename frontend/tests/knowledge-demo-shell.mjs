// Real shell route selection + real member loaders, isolated from React/Next/API imports.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";

const ts = createRequire(import.meta.url)("typescript");
const source = readFileSync(new URL("../components/AppShell.tsx", import.meta.url), "utf8");
const tree = ts.createSourceFile("AppShell.tsx", source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const names = new Set(["isKnowledgeDemoShell", "RouteAwareAppShell", "AppShell", "refreshAuthState", "loadConversations"]);
const definitions = [];
function visit(node) {
  if (ts.isFunctionDeclaration(node) && names.has(node.name?.text)) definitions.push(node.getText(tree));
  ts.forEachChild(node, visit);
}
visit(tree);
assert.equal(definitions.length, names.size);
const compiled = ts.transpileModule(definitions.join("\n"), { compilerOptions: {
  target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React,
} }).outputText;
globalThis.fetch = () => { throw Error("Network forbidden in shell isolation tests"); };

function rig(pathname, search) {
  const calls = [], state = {};
  const location = { pathname, search };
  const context = {
    exports: {}, URLSearchParams, console, process: { env: { NODE_ENV: "test" } },
    React: { createElement: (type, props, ...children) => ({ type, props: props ?? {}, children }) },
    Suspense: "Suspense",
    usePathname: () => location.pathname,
    useSearchParams: () => new URLSearchParams(location.search),
    MemberAppShell: function MemberAppShell() {},
    getCurrentAuthIdentity: async () => {
      calls.push("identity");
      return { userId: "private-id", displayName: "Private Member", provider: "email" };
    },
    getCurrentUserId: () => "private-id",
    listConversations: async () => {
      calls.push("conversations");
      return { conversations: [], offset: 0, total: 0, maxConversations: 100, hasMore: false };
    },
    conversationLoadInFlight: { current: false },
    conversationServerOffset: { current: 0 },
    draftConversationsRef: { current: new Map() },
    sortConversationsNewestFirst: values => values,
  };
  for (const name of new Set(definitions.join("\n").match(/\bset[A-Z]\w+(?=\()/g))) {
    context[name] = value => { state[name] = typeof value === "function" ? value(state[name] ?? []) : value; };
  }
  vm.createContext(context);
  vm.runInContext(compiled, context, { timeout: 1000 });
  async function render() {
    const element = context.RouteAwareAppShell({ children: "public demo content" });
    // Simulate mounting the selected member component by invoking the actual
    // loaders. The public branch must never select it, even with cached identity.
    if (element.type === context.MemberAppShell) {
      await context.refreshAuthState();
      await context.loadConversations();
    }
    return element;
  }
  return { context, location, calls, state, render };
}

test("exact knowledge demo uses public shell with zero auth or conversation reads", async () => {
  const r = rig("/knowledge-map", "demo=1");
  const element = await r.render();
  assert.equal(r.calls.length, 0);
  assert.notEqual(element.type, r.context.MemberAppShell);
  const rendered = JSON.stringify(element);
  assert.match(rendered, /固定資料示範/);
  assert.match(rendered, /返回一般知識地圖/);
  assert.match(rendered, /返回首頁/);
  assert.doesNotMatch(rendered, /Private Member|private-id|sidebar-account|conversation-sidebar/);
});

for (const [pathname, search] of [
  ["/knowledge-map", ""], ["/knowledge-map", "demo=0"],
  ["/chat", "demo=1"], ["/profile", "demo=1"],
  ["/admin", "demo=1"], ["/knowledge-map/other", "demo=1"],
]) {
  test(`${pathname}?${search} retains the real member loaders`, async () => {
    const r = rig(pathname, search);
    const element = await r.render();
    assert.equal(element.type, r.context.MemberAppShell);
    assert.deepEqual(r.calls, ["identity", "conversations"]);
    assert.equal(r.state.setDisplayName, "Private Member");
    assert.equal(r.state.setCurrentUserId, "private-id");
  });
}

test("changing only search params switches shell without leaking cached private identity", async () => {
  const r = rig("/knowledge-map", "");
  await r.render();
  assert.equal(r.state.setDisplayName, "Private Member");
  r.location.search = "demo=1&presentation=1";
  const publicElement = await r.render();
  assert.equal(r.calls.length, 2);
  assert.doesNotMatch(JSON.stringify(publicElement), /Private Member|private-id/);
  r.location.search = "";
  await r.render();
  assert.deepEqual(r.calls, ["identity", "conversations", "identity", "conversations"]);
});

test("SSR Suspense fallback is neutral and does not mount member or page content", () => {
  const r = rig("/knowledge-map", "demo=1");
  const element = r.context.AppShell({ children: "sensitive prior page" });
  assert.equal(element.type, "Suspense");
  assert.equal(element.props.fallback.type, "main");
  assert.equal(element.props.fallback.props["aria-busy"], "true");
  assert.doesNotMatch(JSON.stringify(element.props.fallback), /sensitive prior page|Private Member/);
  assert.equal(r.calls.length, 0);
});
