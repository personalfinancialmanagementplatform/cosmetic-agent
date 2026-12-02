import assert from "node:assert/strict";
import test from "node:test";
import { forwardMemberAuth } from "../lib/member-auth-proxy.ts";
import { safeNextPath } from "../lib/safe-next-path.ts";

// Every upstream is injected; accidental use of real fetch fails immediately.
globalThis.fetch = () => { throw new Error("Network is prohibited in offline tests"); };
const base = "http://127.0.0.1:8010";
test("login redirects reject backslash/control-character authority tricks", () => {
  for (const value of [null, "https://evil.invalid", "//evil.invalid", "/\\evil.invalid", "/\t/evil.invalid", "/\n/evil.invalid"]) {
    assert.equal(safeNextPath(value), "/");
  }
  assert.equal(safeNextPath("/chat?flow=skin_consult#last"), "/chat?flow=skin_consult#last");
});
const request = (init = {}) => new Request("http://localhost:3000/member-auth/password/login", {
  method: "POST", headers: { origin: "http://localhost:3000", cookie: "session=fixture" },
  body: "{}", ...init,
});

test("forwards CSRF evidence, cookies and query once; keeps multiple cookies and no-store", async () => {
  let calls = 0;
  const response = await forwardMemberAuth(request(), ["password", "login"], base, {
    fetchImpl: async (url, init) => {
      calls++;
      assert.equal(String(url), base + "/api/auth/password/login");
      assert.equal(init.redirect, "manual");
      assert.equal(init.headers.get("origin"), "http://localhost:3000");
      assert.equal(init.headers.get("cookie"), "session=fixture");
      assert.equal(new TextDecoder().decode(init.body), "{}");
      const headers = new Headers({ "cache-control": "public", "content-type": "application/json" });
      headers.append("set-cookie", "a=1; Expires=Wed, 01 Jan 2031 00:00:00 GMT; HttpOnly");
      headers.append("set-cookie", "b=2; HttpOnly");
      return new Response('{"ok":true}', { headers });
    },
  });
  assert.equal(calls, 1);
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), { ok: true });
  assert.equal(response.headers.getSetCookie().length, 2);
  assert.equal(response.headers.get("cache-control"), "no-store");
});

test("rejects cross-site, absent Origin, traversal and oversized upload before upstream", async () => {
  for (const headers of [{}, { origin: "https://evil.invalid" }, { origin: "http://localhost:3000", "sec-fetch-site": "cross-site" }]) {
    assert.equal((await forwardMemberAuth(request({ headers }), ["password", "login"], base)).status, 403);
  }
  assert.equal((await forwardMemberAuth(request(), ["..", "admin"], base)).status, 400);
  assert.equal((await forwardMemberAuth(request({ body: "x".repeat(65537) }), ["password", "login"], base)).status, 413);
});

test("OAuth GET keeps callback query, redirect and state cookie", async () => {
  const response = await forwardMemberAuth(new Request("http://localhost:3000/member-auth/google/callback?code=fixture&state=s"), ["google", "callback"], base, {
    fetchImpl: async (url) => {
      assert.equal(new URL(url).search, "?code=fixture&state=s");
      return new Response(null, { status: 302, headers: { location: "/login/google-success", "set-cookie": "state=; Max-Age=0" } });
    },
  });
  assert.equal(response.status, 302);
  assert.equal(response.headers.get("location"), "/login/google-success");
});

test("upstream error is sanitized, single attempt, and preserves rate limit metadata", async () => {
  let calls = 0;
  const failed = await forwardMemberAuth(request(), ["password", "login"], base, {
    fetchImpl: async () => { calls++; throw new Error("SECRET internal credentials"); },
  });
  assert.equal(failed.status, 503);
  assert.doesNotMatch(await failed.text(), /SECRET/);
  assert.equal(calls, 1);
  const limited = await forwardMemberAuth(request(), ["password", "login"], base, {
    fetchImpl: async () => new Response("{}", { status: 429, headers: { "retry-after": "60" } }),
  });
  assert.equal(limited.status, 429);
  assert.equal(limited.headers.get("retry-after"), "60");
});

test("deadline aborts headers and stalled bodies without retries", async () => {
  let calls = 0;
  const stalled = await forwardMemberAuth(request(), ["password", "login"], base, {
    timeoutMs: 20,
    fetchImpl: async (_url, { signal }) => {
      calls++;
      return new Promise((_, reject) => signal.addEventListener("abort", () => reject(new Error("aborted")), { once: true }));
    },
  });
  assert.equal(stalled.status, 503);
  assert.equal(calls, 1);
  let cancelled = false;
  const stalledBody = await forwardMemberAuth(request(), ["password", "login"], base, {
    timeoutMs: 20,
    fetchImpl: async () => new Response(new ReadableStream({ cancel() { cancelled = true; } })),
  });
  assert.equal(stalledBody.status, 503);
  assert.equal(cancelled, true);
});

test("limits upstream bytes and handles no-content and caller disconnect", async () => {
  const oversized = await forwardMemberAuth(request(), ["password", "login"], base, {
    fetchImpl: async () => new Response("x".repeat(1024 * 1024 + 1)),
  });
  assert.equal(oversized.status, 503);
  const empty = await forwardMemberAuth(request(), ["logout"], base, {
    fetchImpl: async () => new Response(null, { status: 204 }),
  });
  assert.equal(empty.status, 204);
  const abort = new AbortController();
  abort.abort();
  assert.equal((await forwardMemberAuth(request({ signal: abort.signal }), ["logout"], base)).status, 503);
});
