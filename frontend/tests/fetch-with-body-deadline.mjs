import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import vm from "node:vm";
import { fetchWithBodyDeadline, RequestDeadlineExceeded } from "../lib/fetch-with-body-deadline.ts";

globalThis.fetch = () => { throw new Error("Network prohibited in offline transport tests"); };
const timeout = (fetchImpl, extra = {}) => ({ timeoutMs: 20, fetchImpl, ...extra });

test("successful response is fully read, retains status/headers, and sends once", async () => {
  let calls = 0;
  const response = await fetchWithBodyDeadline("http://unused.invalid", { credentials: "include" }, timeout(async (_input, init) => {
    calls++;
    assert.equal(init.credentials, "include");
    return Response.json({ ok: true }, { status: 202, headers: { "x-test": "retained" } });
  }));
  assert.equal(response.status, 202);
  assert.equal(response.headers.get("x-test"), "retained");
  assert.deepEqual(await response.json(), { ok: true });
  assert.equal(calls, 1);
});

test("deadline covers stalled headers without retry even when transport ignores abort", async () => {
  let signal, calls = 0;
  await assert.rejects(fetchWithBodyDeadline("http://unused.invalid", {}, timeout((_input, init) => {
    signal = init.signal; calls++;
    return new Promise(() => {});
  })), RequestDeadlineExceeded);
  assert.equal(signal.aborted, true);
  assert.equal(calls, 1);
});

test("deadline covers stalled body after successful headers and cancels its reader", async () => {
  let cancelled = false, signal;
  await assert.rejects(fetchWithBodyDeadline("http://unused.invalid", {}, timeout(async (_input, init) => {
    signal = init.signal;
    return new Response(new ReadableStream({ cancel() { cancelled = true; } }));
  })), RequestDeadlineExceeded);
  assert.equal(signal.aborted, true);
  assert.equal(cancelled, true);
});

test("caller cancellation is preserved for Request input and is not a timeout", async () => {
  const caller = new AbortController();
  const reason = new Error("user-navigation");
  let calls = 0;
  const pending = fetchWithBodyDeadline(new Request("http://unused.invalid", { signal: caller.signal }), {}, {
    timeoutMs: 1000, fetchImpl: () => { calls++; return new Promise(() => {}); },
  });
  caller.abort(reason);
  await assert.rejects(pending, error => error === reason);
  assert.equal(calls, 1);
  const before = new AbortController(); before.abort(reason);
  await assert.rejects(fetchWithBodyDeadline("http://unused.invalid", { signal: before.signal }, timeout(() => {
    throw new Error("Must not dispatch a cancelled request");
  })), error => error === reason);
});

test("body size limit fails once and no-content responses stay valid", async () => {
  let calls = 0;
  await assert.rejects(fetchWithBodyDeadline("http://unused.invalid", {}, timeout(async () => {
    calls++;
    return new Response("12345");
  }, { maxBytes: 4 })), /回應過大/);
  assert.equal(calls, 1);
  const response = await fetchWithBodyDeadline("http://unused.invalid", {}, timeout(async () => new Response(null, { status: 204 })));
  assert.equal(response.status, 204);
});

const ts = createRequire(import.meta.url)("typescript");
function load(file, transport) {
  const source = ts.transpileModule(readFileSync(new URL("../lib/" + file, import.meta.url), "utf8"), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
  }).outputText;
  const context = {
    exports: {}, URLSearchParams, Headers, AbortSignal, AbortController,
    fetch: globalThis.fetch,
    require: name => {
      if (name === "@/lib/api-origin") return { API_ORIGIN: "", browserMemberAuthBase: () => "/member-auth", browserMemberAuthUrl: path => "/member-auth" + path };
      if (name === "@/lib/query-cache") return { queryCached: (_key, loader) => loader(), invalidateQuery: () => {} };
      if (name === "@/lib/fetch-with-body-deadline") return { fetchWithBodyDeadline: transport, RequestDeadlineExceeded };
      throw new Error("Unexpected import: " + name);
    },
  };
  vm.runInNewContext(source, context);
  return context.exports;
}

test("all three report readers retain 30-second body deadline and map timeout to status 408", async () => {
  const calls = [];
  const api = load("skin-tracking-api.ts", async (url, init, options) => {
    calls.push({ url, init, options }); throw new RequestDeadlineExceeded();
  });
  for (const run of [api.getCurrentSkinReport, api.getSkinReportRecommendations, api.getPartnerSkinReportRecommendations]) {
    await assert.rejects(run(), error => error instanceof api.SkinTrackingApiError && error.status === 408);
  }
  assert.equal(calls.length, 3);
  assert.ok(calls.every(call => call.options.timeoutMs === 30_000 && call.init.credentials === "include"));
});

test("account and quiz readers/writers use bounded transport and preserve method/payload", async () => {
  const calls = [];
  const account = load("account-api.ts", async (url, init, options) => {
    calls.push({ url, init, options }); return Response.json({ ok: true });
  });
  await account.getAccountSecurity();
  await account.changeAccountUsername("changed");
  await account.requestPublicPasswordRecovery("fixture@example.invalid");
  const quiz = load("quiz-api.ts", async (url, init, options) => {
    calls.push({ url, init, options }); return Response.json({ ok: true, questions: [] });
  });
  assert.equal((await quiz.getQuizQuestions()).length, 0);
  await quiz.submitQuiz("fixture-user", { q1: "a1" });
  await quiz.getLatestQuizResult("fixture-user");
  assert.equal(calls.length, 6);
  assert.ok(calls.every(call => call.options.timeoutMs === 15_000 && call.init.credentials === "include"));
  assert.equal(calls[1].init.method, "PATCH");
  assert.deepEqual(JSON.parse(calls[1].init.body), { username: "changed" });
  assert.equal(calls[2].init.method, "POST");
  assert.equal(calls[4].init.method, "POST");
});

test("skin record and tracking writes keep POST payload and 30-second deadline without retries", async () => {
  const calls = [];
  const api = load("skin-tracking-api.ts", async (url, init, options) => {
    calls.push({ url, init, options });
    return Response.json({ ok: true });
  });
  const record = { recordDate: "2026-12-01", region: "chin", conditions: ["痘痘"], severity: 2, notes: "fixture", sessionId: "session-fixture" };
  await api.createSkinRecord(record);
  await api.sendSkinTrackingMessage({ message: "fixture message", sessionId: "session-fixture" }, "fixture-token");
  assert.equal(calls.length, 2);
  assert.equal(calls[0].url, "/api/skin-records/frontend");
  assert.equal(calls[1].url, "/api/skin-tracking/message");
  assert.deepEqual(JSON.parse(calls[0].init.body), {
    recordDate: record.recordDate, region: record.region, conditions: record.conditions,
    severity: record.severity, notes: record.notes, session_id: record.sessionId,
  });
  assert.deepEqual(JSON.parse(calls[1].init.body), { message: "fixture message", session_id: "session-fixture" });
  assert.equal(calls[1].init.headers.Authorization, "Bearer fixture-token");
  assert.ok(calls.every(call => call.init.method === "POST" && call.init.credentials === "include" && call.options.timeoutMs === 30_000));
  let failures = 0;
  const failing = load("skin-tracking-api.ts", async () => { failures++; throw new RequestDeadlineExceeded(); });
  await assert.rejects(failing.createSkinRecord(record), RequestDeadlineExceeded);
  assert.equal(failures, 1);
  await assert.rejects(failing.sendSkinTrackingMessage({ message: "fixture", sessionId: "session-fixture" }), RequestDeadlineExceeded);
  assert.equal(failures, 2);
});
