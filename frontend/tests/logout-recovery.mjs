import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const ts = createRequire(import.meta.url)('typescript');
const source = readFileSync(new URL('../lib/auth-client.ts', import.meta.url), 'utf8');
const code = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText;
function rig(outcomes) {
  const calls = [], events = [], removed = [];
  const storage = { length: 0, removeItem: key => removed.push(key), setItem: (...args) => events.push(args) };
  const context = { exports: {}, AbortSignal, Date,
    require: name => { if (name === '@/lib/query-cache') return { clearQueryCache() {} }; assert.equal(name, '@/lib/api-origin'); return { browserMemberAuthUrl: path => '/api/auth' + path }; },
    window: { localStorage: storage, sessionStorage: storage },
    fetch: async (url, init) => { calls.push({ url, init }); const result = outcomes.shift(); if (result instanceof Error) throw result; assert.ok(result, 'No unexpected requests'); return result; },
  };
  vm.runInNewContext(code, context);
  return { logout: context.exports.logoutCurrentSession, calls, events, removed };
}
test('successful logout clears identity and broadcasts once', async () => {
  const r = rig([{ ok: true, status: 200 }]); await r.logout();
  assert.equal(r.calls.length, 1); assert.equal(r.events.length, 1); assert.ok(r.removed.includes('blink_user_id'));
});
test('timed out logout reconciles a revoked session without repeating POST', async () => {
  const r = rig([new Error('timeout'), { status: 401 }]); await r.logout();
  assert.deepEqual(r.calls.map(c => c.url), ['/api/auth/logout', '/api/auth/session']);
  assert.equal(r.calls[0].init.method, 'POST'); assert.equal(r.calls[1].init.method, undefined);
  assert.equal(r.calls[1].init.cache, 'no-store'); assert.equal(r.events.length, 1);
});
for (const status of [200, 403, 503]) {
  test(`failed logout with verification ${status} never reports success`, async () => {
    const r = rig([{ ok: false, status: 503 }, { status }]);
    await assert.rejects(r.logout(), /無法確認登出/); assert.equal(r.calls.length, 2); assert.equal(r.events.length, 0);
  });
}
test('unreachable verification stays unconfirmed', async () => {
  const r = rig([new Error('timeout'), new Error('offline')]);
  await assert.rejects(r.logout(), /無法確認登出/); assert.equal(r.calls.length, 2); assert.equal(r.events.length, 0);
});
