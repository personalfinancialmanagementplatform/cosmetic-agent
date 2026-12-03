import assert from "node:assert/strict";
import test from "node:test";
import vm from "node:vm";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const ts = createRequire(import.meta.url)("typescript");
const source = readFileSync(
  new URL("../lib/knowledge-products.ts", import.meta.url),
  "utf8",
);
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.CommonJS,
  },
}).outputText;
function setup(body, status = 200) {
  const calls = [];
  const sandbox = {
    exports: {},
    URL,
    Error,
    Set,
    require(name) {
      if (name.endsWith("api-origin")) return { API_ORIGIN: "" };
      if (name.endsWith("fetch-with-body-deadline"))
        return {
          async fetchWithBodyDeadline(...args) {
            calls.push(args);
            return { ok: status === 200, status, json: async () => body };
          },
        };
      throw Error("No imports/network allowed: " + name);
    },
  };
  vm.runInNewContext(compiled, sandbox);
  return { ...sandbox.exports, calls };
}
const body = {
  node_id: "ingredient_glycerin",
  node_name: "甘油",
  products: [],
  ingredients: [],
  offset: 0,
  has_more: false,
  notice: "",
};
test("supported ingredient loads bounded first page with browser credentials", async () => {
  const x = setup(body);
  await x.loadKnowledgeProducts(body.node_id, 0, new AbortController().signal);
  assert.equal(x.calls.length, 1);
  assert.equal(x.calls[0][1].credentials, "include");
  assert.equal(x.calls[0][2].timeoutMs, 15000);
  assert.match(x.calls[0][0], /ingredient_glycerin\?offset=0&limit=6$/);
});
test("unsupported ingredient never sends a request", async () => {
  const x = setup(body);
  await assert.rejects(
    x.loadKnowledgeProducts(
      "ingredient_retinol",
      0,
      new AbortController().signal,
    ),
  );
  assert.equal(x.calls.length, 0);
});
test("wrong-ingredient response cannot be displayed", async () => {
  const x = setup({ ...body, node_id: "ingredient_ceramide" });
  await assert.rejects(
    x.loadKnowledgeProducts(body.node_id, 0, new AbortController().signal),
  );
});
test("unsafe source URLs and incomplete products are rejected", async () => {
  const x = setup({
    ...body,
    products: [
      {
        id: "a",
        name: "商品",
        matched_ingredient: "Glycerin",
        source_url: "javascript:alert(1)",
        ingredient_source_url: "https://shop.example/",
      },
    ],
  });
  await assert.rejects(
    x.loadKnowledgeProducts(body.node_id, 0, new AbortController().signal),
  );
  assert.equal(x.safeProductUrl("https://user:password@example.com/"), false);
});
test("failure is not treated as an empty successful product list", async () => {
  const x = setup({}, 503);
  await assert.rejects(
    x.loadKnowledgeProducts(body.node_id, 0, new AbortController().signal),
    /暫時無法載入/,
  );
  assert.equal(x.calls.length, 1);
});
