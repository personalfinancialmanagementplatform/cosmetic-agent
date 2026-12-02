import { readChatSource } from "./chat-source.mjs";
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
const source = readChatSource();
const tree = ts.createSourceFile("page.tsx", source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const definitions = [];
const calls = [];
function visit(node) {
  if (ts.isFunctionDeclaration(node) && ["currentRequestFlow", "rememberAssistantResponse", "getAssistantRouteStorageKey", "getStoredAssistantRoute", "saveAssistantRoute"].includes(node.name?.text)) definitions.push(node.getText(tree).replace(/^export /, ""));
  if (ts.isCallExpression(node)) calls.push(node);
  ts.forEachChild(node, visit);
}
visit(tree);
assert.equal(definitions.length, 5);
function rig(storage = new Map(), requestedFlow = "skin_consult") {
  const helper = { exports: {} };
  vm.createContext(helper);
  vm.runInContext(compile(read("lib/chat-request-flow.ts")), helper);
  const context = {
    ...helper.exports, requestedFlow, userId: "user-a", conversationId: "chat-a",
    CHAT_ASSISTANT_ROUTE_KEY: "blink_chat_assistant_route", window: {},
    confirmedRequestFlow: { current: null }, displayRoute: "clarify",
    sessionStorage: { getItem: key => storage.get(key) ?? null, setItem: (key, value) => storage.set(key, value) },
    setActiveAssistantRoute: route => { context.displayRoute = route; },
  };
  vm.createContext(context);
  vm.runInContext(compile(definitions.join("\n")), context);
  return context;
}

test("new conversation uses URL seed and excludes quiz from backend flow", () => {
  assert.equal(rig().currentRequestFlow(), "skin_consult");
  assert.equal(rig(new Map(), "product_search").currentRequestFlow(), "product_search");
  assert.equal(rig(new Map(), "customer_quiz").currentRequestFlow(), undefined);
});

test("confirmed cycle to record persists across the next two sends", () => {
  const r = rig();
  assert.equal(r.currentRequestFlow(), "skin_consult");
  r.rememberAssistantResponse({ route: "skin_record", next_flow: "skin_record" });
  assert.equal(r.currentRequestFlow(), "skin_record");
  r.rememberAssistantResponse({ route: "skin_record" });
  assert.equal(r.currentRequestFlow(), "skin_record");
});

test("refresh restores confirmed domain before the original URL and supports old route cache", () => {
  const storage = new Map();
  rig(storage).rememberAssistantResponse({ route: "skin_record" });
  assert.equal(rig(storage).currentRequestFlow(), "skin_record");
  storage.delete("blink_chat_assistant_route:user-a:chat-a:request-flow");
  assert.equal(rig(storage).currentRequestFlow(), "skin_record");
});

test("completed record keeps display label but next turn and refresh use auto", () => {
  const storage = new Map(), r = rig(storage);
  r.rememberAssistantResponse({ route: "skin_record", next_flow: "auto" });
  assert.equal(r.displayRoute, "skin_record");
  assert.equal(r.currentRequestFlow(), "auto");
  assert.equal(rig(storage).currentRequestFlow(), "auto");
});

test("clarify and emergency never become request flows", () => {
  const r = rig();
  r.rememberAssistantResponse({ route: "skin_record" });
  for (const route of ["clarify", "emergency", "small_talk"]) {
    r.rememberAssistantResponse({ route, next_flow: route });
    assert.equal(r.currentRequestFlow(), "skin_record");
  }
});

test("conversation identity isolates flow and storage failures preserve current turn", () => {
  const r = rig();
  r.rememberAssistantResponse({ route: "skin_record" });
  r.conversationId = "chat-b";
  assert.equal(r.currentRequestFlow(), "skin_consult");
  r.userId = "user-b";
  r.sessionStorage.getItem = () => { throw Error("storage unavailable"); };
  r.sessionStorage.setItem = () => { throw Error("storage unavailable"); };
  r.rememberAssistantResponse({ route: "product_search" });
  assert.equal(r.currentRequestFlow(), "product_search");
});

test("both send entries use current flow and all three completion paths remember result", () => {
  const sends = calls.filter(node => node.expression.getText(tree) === "sendRootMessageStreamWhenAvailable");
  assert.equal(sends.length, 2);
  for (const send of sends) {
    const flow = send.arguments[0].properties.find(node => node.name?.getText(tree) === "flow");
    assert.equal(flow.initializer.getText(tree), "currentRequestFlow()");
  }
  assert.equal(calls.filter(node => node.expression.getText(tree) === "rememberAssistantResponse").length, 3);
  assert.match(source, /const restoredRoute\s*=\s*getStoredAssistantRoute\(userId, conversationId\) \|\| requestedFlow/);
});
