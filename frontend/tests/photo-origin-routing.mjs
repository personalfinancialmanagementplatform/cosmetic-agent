import assert from "node:assert/strict";
import test, { after } from "node:test";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const ts = createRequire(import.meta.url)("typescript");
const read = path => readFileSync(new URL("../" + path, import.meta.url), "utf8");
const compile = source => ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 },
}).outputText;
const uri = source => "data:text/javascript;base64," + Buffer.from(source).toString("base64");
const before = {
  fetch: globalThis.fetch, timeout: AbortSignal.timeout,
  origins: process.env.PHOTO_ALLOWED_ORIGINS, model: process.env.PHOTO_MODEL_BASE_URL,
};
process.env.PHOTO_MODEL_BASE_URL = "http://127.0.0.1:9999";
delete process.env.PHOTO_ALLOWED_ORIGINS;
const calls = [];
let authStatus = 200, modelStatus = 200, modelError = "busy", healthBusy = false, stallBody = false;
let sequence = 0;
const json = (body, status = 200) => Response.json(body, { status });
globalThis.fetch = async (target, options = {}) => {
  const url = String(target);
  calls.push({ url, options });
  if (url === "http://auth.fixture.invalid/api/auth/session") {
    return json(authStatus === 200 ? { account: { user_id: "fixture-" + (++sequence) } } : {}, authStatus);
  }
  if (url === "http://127.0.0.1:9999/health") return json({ ready: true, busy: healthBusy });
  if (url === "http://127.0.0.1:9999/analyze") {
    if (stallBody) return new Response(new ReadableStream(), { headers: { "Content-Type": "application/json" } });
    if (modelStatus !== 200) return json({ error: modelError }, modelStatus);
    return json({ status: "needs_confirmation", observation: {
      image_scope: "face", observations: [{ tag: "redness", region: "cheek", evidence: "mock observation" }],
      limitations: ["mock limitation"], follow_up_question: "mock question",
    } });
  }
  throw new Error("Real network prohibited; unexpected URL in mock transport");
};
const stubNext = uri("export const NextResponse = Response;");
const routeSource = compile(read("app/api/skin-photo/route.ts"))
  .replaceAll('"next/server"', JSON.stringify(stubNext))
  .replaceAll('"@/lib/api-origin"', JSON.stringify(uri('export const serverMemberAuthOrigin=()=>"http://auth.fixture.invalid";')))
  .replaceAll('"@/lib/photo-request-limits"', JSON.stringify(uri(compile(read("lib/photo-request-limits.ts")))))
  .replaceAll('"@/lib/photo-origin-policy"', JSON.stringify(uri(compile(read("lib/photo-origin-policy.ts")))));
const { GET, POST, OPTIONS } = await import(uri(routeSource));
function request({ origin = "https://www.blinkai.tw", method = "POST", headers = {}, body, url = "https://api.blinkai.tw/api/skin-photo" } = {}) {
  const req = new Request(url, {
    method, headers: { host: new URL(url).host, origin, cookie: "blink_session=mock-only", ...headers },
    ...(method === "POST" ? { body: body ?? '{"sample":true}' } : {}),
  });
  req.nextUrl = new URL(url);
  return req;
}
function cors(response, origin = "https://www.blinkai.tw") {
  assert.equal(response.headers.get("access-control-allow-origin"), origin);
  assert.equal(response.headers.get("access-control-allow-credentials"), "true");
  assert.match(response.headers.get("vary"), /Origin/);
  assert.equal(response.headers.get("cache-control"), "no-store");
}
after(() => {
  globalThis.fetch = before.fetch; AbortSignal.timeout = before.timeout;
  for (const [name, value] of [["PHOTO_ALLOWED_ORIGINS", before.origins], ["PHOTO_MODEL_BASE_URL", before.model]]) {
    if (value === undefined) delete process.env[name]; else process.env[name] = value;
  }
});

test("official frontend OPTIONS is credentialed and performs no auth/model work", () => {
  const beforeCalls = calls.length;
  for (const origin of ["https://www.blinkai.tw", "https://blinkai.tw"]) {
    const response = OPTIONS(request({ origin, method: "OPTIONS", headers: {
      "access-control-request-method": "POST", "access-control-request-headers": "content-type",
    } }));
    assert.equal(response.status, 204); cors(response, origin);
    assert.equal(response.headers.get("access-control-allow-headers"), "Content-Type");
  }
  assert.equal(calls.length, beforeCalls);
});

test("untrusted, malformed, null and missing origins cannot reach upstream", async () => {
  const beforeCalls = calls.length;
  for (const origin of ["https://evil.invalid", "https://www.blinkai.tw.evil.invalid", "https://www.blinkai.tw/path", "https://user:pass@www.blinkai.tw", "null", ""]) {
    const denied = await POST(request({ origin }));
    assert.equal(denied.status, 403); assert.equal((await denied.json()).error, "origin_not_allowed");
    assert.equal(denied.headers.get("access-control-allow-origin"), null);
  }
  assert.equal(calls.length, beforeCalls);
});

test("preflight refuses unrelated methods and client-controlled extra headers", () => {
  for (const headers of [
    { "access-control-request-method": "DELETE" },
    { "access-control-request-method": "POST", "access-control-request-headers": "Content-Type, X-Forwarded-Host" },
  ]) {
    const response = OPTIONS(request({ method: "OPTIONS", headers }));
    assert.equal(response.status, 403); cors(response);
  }
});

test("configured origins are exact HTTPS origins and invalid configuration fails closed", async () => {
  process.env.PHOTO_ALLOWED_ORIGINS = "https://staging.blinkai.tw,*,null,http://bad.invalid,https://wrong.invalid/path";
  const response = OPTIONS(request({ origin: "https://staging.blinkai.tw", method: "OPTIONS", headers: { "access-control-request-method": "POST" } }));
  assert.equal(response.status, 204); cors(response, "https://staging.blinkai.tw");
  assert.equal((await POST(request())).status, 403, "An explicit list replaces defaults");
  assert.equal((await POST(request({ origin: "https://wrong.invalid" }))).status, 403);
  delete process.env.PHOTO_ALLOWED_ORIGINS;
});

test("hosted POST preserves API session cookie only for auth, and returns CORS", async () => {
  const beforeCalls = calls.length;
  const response = await POST(request());
  assert.equal(response.status, 200); cors(response);
  const made = calls.slice(beforeCalls);
  assert.equal(made.length, 2);
  assert.equal(made[0].options.headers.get("cookie"), "blink_session=mock-only");
  assert.equal(new Headers(made[1].options.headers).has("cookie"), false);
  assert.equal(made[1].options.redirect, "error");
  const body = await response.json();
  assert.equal(body.requires_user_confirmation, true); assert.equal(body.eligible_for_auto_save, false);
});

test("auth 401 and 403 remain distinct and both expose safe credentialed errors", async () => {
  for (const [status, error] of [[401, "login_required"], [403, "access_denied"]]) {
    authStatus = status;
    const beforeCalls = calls.length;
    const response = await POST(request());
    assert.equal(response.status, status); cors(response);
    assert.deepEqual(await response.json(), { error }); assert.equal(calls.length - beforeCalls, 1);
  }
  authStatus = 200;
});

test("busy health stays visible across hosted CORS and never calls analysis", async () => {
  healthBusy = true; const beforeCalls = calls.length;
  const response = await GET(request({ method: "GET" }));
  assert.equal(response.status, 200); cors(response);
  assert.deepEqual(await response.json(), { ready: true, busy: true });
  assert.equal(calls.length - beforeCalls, 1); assert.ok(calls.at(-1).url.endsWith("/health"));
  healthBusy = false;
});

test("model busy response and invalid uploads keep CORS without retry", async () => {
  modelStatus = 429;
  let beforeCalls = calls.length;
  const busy = await POST(request());
  assert.equal(busy.status, 429); cors(busy); assert.deepEqual(await busy.json(), { error: "busy" });
  assert.equal(calls.length - beforeCalls, 2);
  modelStatus = 200; beforeCalls = calls.length;
  const invalid = await POST(request({ body: '{"image_base64":"%%=="}' }));
  assert.equal(invalid.status, 400); cors(invalid);
  assert.equal(calls.length - beforeCalls, 1, "Invalid image must never reach analysis");
});

test("stalled model response body times out once and retains CORS", async () => {
  stallBody = true; AbortSignal.timeout = value => before.timeout(Math.min(value, 30));
  // Keep one harmless timer alive while the native timeout's timer is unref'd.
  const keepAlive = setTimeout(() => {}, 1000);
  const beforeCalls = calls.length;
  try {
    const response = await POST(request());
    assert.equal(response.status, 503); cors(response);
    assert.deepEqual(await response.json(), { error: "inference_unavailable" });
    assert.equal(calls.length - beforeCalls, 2);
  } finally { clearTimeout(keepAlive); stallBody = false; AbortSignal.timeout = before.timeout; }
});

test("same-origin local use and no-Origin managed health checks remain supported", async () => {
  const local = await POST(request({ url: "http://localhost:3000/api/skin-photo", origin: "http://localhost:3000" }));
  assert.equal(local.status, 200); cors(local, "http://localhost:3000");
  const health = await GET();
  assert.equal(health.status, 200); assert.equal(health.headers.get("access-control-allow-origin"), null);
  const beforeCalls = calls.length;
  assert.equal((await GET(request({ method: "GET", origin: "https://evil.invalid" }))).status, 403);
  assert.equal(calls.length, beforeCalls);
});
