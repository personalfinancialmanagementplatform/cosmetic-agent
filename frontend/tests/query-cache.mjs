import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";

const ts = createRequire(import.meta.url)("typescript");
const source = ts.transpileModule(
  readFileSync(new URL("../lib/query-cache.ts", import.meta.url), "utf8"),
  { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } },
).outputText;

function cache() {
  let now = 0;
  const context = {
    exports: {},
    Date: { now: () => now },
    fetch() { throw new Error("Network forbidden in cache regression"); },
    require() { throw new Error("External modules forbidden in cache regression"); },
  };
  vm.runInNewContext(source, context, { timeout: 1000 });
  return { ...context.exports, advance: ms => { now += ms; } };
}

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

test("same-key reads coalesce and cached values expire", async () => {
  const api = cache(), pending = deferred();
  let calls = 0;
  const load = () => { calls++; return pending.promise; };
  const one = api.queryCached("profile:member", load, 100);
  const two = api.queryCached("profile:member", load, 100);
  assert.equal(calls, 1);
  pending.resolve("saved");
  assert.deepEqual(await Promise.all([one, two]), ["saved", "saved"]);
  assert.equal(await api.queryCached("profile:member", load, 100), "saved");
  assert.equal(calls, 1);
  api.advance(101);
  await api.queryCached("profile:member", load, 100);
  assert.equal(calls, 2);
});

test("check-in invalidation prevents a late pre-save result overwriting new status", async () => {
  const api = cache(), old = deferred();
  const previous = api.queryCached("checkin:status:member", () => old.promise);
  api.invalidateQuery("checkin:status:member");
  assert.equal(await api.queryCached("checkin:status:member", async () => "checked-in"), "checked-in");
  old.resolve("not-checked-in");
  assert.equal(await previous, "not-checked-in");
  assert.equal(await api.queryCached("checkin:status:member", async () => assert.fail("must use new cache")), "checked-in");
});

test("retired request completion cannot remove a newer pending read", async () => {
  const api = cache(), old = deferred(), fresh = deferred();
  const previous = api.queryCached("report:member", () => old.promise);
  api.invalidateQuery("report:");
  const next = api.queryCached("report:member", () => fresh.promise);
  old.resolve("old");
  await previous;
  const joined = api.queryCached("report:member", () => assert.fail("must coalesce new read"));
  fresh.resolve("new");
  assert.deepEqual(await Promise.all([next, joined]), ["new", "new"]);
});

test("prefix invalidation clears saved and pending reports, preserving unrelated reads", async () => {
  const api = cache(), old = deferred(), unrelated = deferred();
  await api.queryCached("report:saved", async () => "old-saved");
  const previous = api.queryCached("report:pending", () => old.promise);
  const profile = api.queryCached("profile:member", () => unrelated.promise);
  api.invalidateQuery("report:");
  old.resolve("old-pending");
  await previous;
  assert.equal(await api.queryCached("report:saved", async () => "new-saved"), "new-saved");
  assert.equal(await api.queryCached("report:pending", async () => "new-pending"), "new-pending");
  const joined = api.queryCached("profile:member", () => assert.fail("unrelated request must remain"));
  unrelated.resolve("profile");
  assert.deepEqual(await Promise.all([profile, joined]), ["profile", "profile"]);
});

test("clearQueryCache prevents old reads repopulating the cleared cache", async () => {
  const api = cache(), old = deferred();
  await api.queryCached("saved", async () => "old-saved");
  const previous = api.queryCached("pending", () => old.promise);
  api.clearQueryCache();
  old.resolve("old-pending");
  await previous;
  assert.equal(await api.queryCached("pending", async () => "fresh"), "fresh");
  assert.equal(await api.queryCached("saved", async () => "fresh"), "fresh");
});

test("failed reads are not cached or retried automatically", async () => {
  const api = cache();
  let calls = 0;
  await assert.rejects(api.queryCached("key", async () => { calls++; throw new Error("offline"); }), /offline/);
  assert.equal(calls, 1);
  assert.equal(await api.queryCached("key", async () => { calls++; return "recovered"; }), "recovered");
  assert.equal(calls, 2);
});
