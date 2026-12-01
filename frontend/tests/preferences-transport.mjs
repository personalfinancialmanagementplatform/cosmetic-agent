import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";
import vm from "node:vm";

const ts = createRequire(import.meta.url)("typescript");
const source = ts.transpileModule(readFileSync(new URL("../lib/preferences-api.ts", import.meta.url), "utf8"), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;

function client(status) {
  const calls = [];
  const context = {
    exports: {}, Headers, AbortSignal,
    require: name => { assert.equal(name, "@/lib/api-origin"); return { API_ORIGIN: "" }; },
    fetch: async (url, init) => {
      calls.push({ url, init });
      return new Response(JSON.stringify({ detail: "internal details must not be displayed" }), { status });
    },
  };
  vm.runInNewContext(source, context);
  return { api: context.exports, calls };
}

test("preference authentication, origin rejection and missing deployment stay distinguishable", async () => {
  const errors = [];
  for (const status of [401, 403, 404]) {
    const { api, calls } = client(status);
    await assert.rejects(api.getRecommendationPreferences(), error => {
      errors.push(error.message);
      assert.doesNotMatch(error.message, /internal details/);
      return true;
    });
    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/api/user/preferences");
    assert.equal(calls[0].init.credentials, "include");
    assert.equal(calls[0].init.method, "GET");
    assert.ok(calls[0].init.signal);
  }
  assert.match(errors[0], /重新登入/);
  assert.doesNotMatch(errors[1], /重新登入|登入狀態已失效/);
  assert.doesNotMatch(errors[2], /儲存|重新登入/);
  assert.equal(new Set(errors).size, 3);
});
