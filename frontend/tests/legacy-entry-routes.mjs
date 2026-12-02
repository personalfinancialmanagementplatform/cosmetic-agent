import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript";

function page(name) {
  const source = readFileSync(new URL(`../app/${name}/page.tsx`, import.meta.url), "utf8");
  const exports = {};
  const Redirect = class extends Error { constructor(url) { super("redirect"); this.url = url; } };
  vm.runInNewContext(ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText, { exports, URLSearchParams, require(name) {
    assert.equal(name, "next/navigation");
    return { redirect: url => { throw new Redirect(url); } };
  } });
  return async params => {
    try { await exports.default({ searchParams: Promise.resolve(params) }); }
    catch (error) {
      assert.ok(error instanceof Redirect);
      return new URL(error.url, "https://fixture.invalid");
    }
    assert.fail("A retired route must redirect before rendering");
  };
}

for (const [name, flow] of [["products", "product_search"], ["skin-consult", "skin_consult"]]) {
  test(`${name} preserves text while forcing the maintained flow`, async () => {
    const redirect = page(name);
    const url = await redirect({ message: "保濕 & 便宜 ?", flow: "customer_quiz", next: "https://example.invalid" });
    assert.equal(url.pathname, "/chat");
    assert.equal(url.searchParams.get("flow"), flow);
    assert.equal(url.searchParams.get("message"), "保濕 & 便宜 ?");
    assert.equal(url.searchParams.get("new"), "1");
    assert.equal(url.searchParams.get("draft"), "1");
    assert.equal(url.searchParams.has("next"), false);
  });
  test(`${name} ignores blank or repeated message parameters`, async () => {
    const redirect = page(name);
    for (const message of [undefined, "  ", ["first", "second"]]) {
      assert.equal((await redirect({ message })).searchParams.has("message"), false);
    }
  });
}
