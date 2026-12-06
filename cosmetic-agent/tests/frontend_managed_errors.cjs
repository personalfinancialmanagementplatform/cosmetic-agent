// Offline compatibility checks against the actual frontend API module.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const repo = process.argv[2] || path.resolve(__dirname, '../..');
const ts = require(process.env.BLINK_TYPESCRIPT_MODULE || path.join(repo, 'frontend/node_modules/typescript'));
const file = path.join(repo, 'frontend/lib/api.ts');
const source = fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : execFileSync('git', ['show', 'HEAD:frontend/lib/api.ts'], {cwd: repo, encoding: 'utf8'});
let fetchImpl = () => { throw Error('Network access forbidden'); };
const moduleObject = {exports: {}};
const context = vm.createContext({
  exports: moduleObject.exports, module: moduleObject,
  require(name) {
    if (name === '@/lib/api-origin') return {API_ORIGIN: 'http://offline.invalid'};
    if (name === '@/lib/query-cache') return {invalidateQuery() {}, queryCached: (_, fn) => fn()};
    throw Error('Unexpected module: ' + name);
  },
  process: {env: {NEXT_PUBLIC_USE_MOCK: 'false'}},
  fetch: (...args) => fetchImpl(...args), AbortSignal, TextDecoder, TextEncoder,
  URLSearchParams, Response, Uint8Array, setTimeout, clearTimeout,
});
vm.runInContext(ts.transpileModule(source, {compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022}}).outputText, context);
const api = moduleObject.exports;
const input = {message: 'offline test', userId: 'fixture', requestId: 'offline-fixture'};
const payload = {status: 'degraded', error_code: 'mcp_output_validation_error', retryable: false,
  trace_id: 'fixture-trace', task_id: 'fixture-task', message: 'partial answer; remaining check unavailable'};
const errorCheck = error => {
  assert(error instanceof api.ChatRequestRejectedError);
  assert.equal(error.status, 503);
  assert.equal(error.code, payload.error_code);
  assert.equal(error.retryable, false);
  assert.equal(error.message, payload.message);
  return true;
};
(async () => {
  let calls = 0;
  fetchImpl = async () => { calls++; return Response.json(payload, {status: 503}); };
  await assert.rejects(api.sendRootMessage(input), errorCheck);
  assert.equal(calls, 1);
  let deltas = [];
  calls = 0;
  fetchImpl = async () => { calls++; return new Response('event: delta\ndata: {"text":"partial answer"}\n\nevent: error\ndata: ' + JSON.stringify(payload) + '\n\n'); };
  await assert.rejects(api.sendRootMessageStream(input, x => deltas.push(x)), errorCheck);
  assert.equal(calls, 1);
  assert.deepEqual(deltas, ['partial answer']);
  fetchImpl = async () => new Response('event: done\ndata: {"reply":"complete answer"}\n\n');
  assert.equal((await api.sendRootMessageStream(input, () => {})).reply, 'complete answer');
  fetchImpl = async () => Response.json({reply: 'complete answer'});
  assert.equal((await api.sendRootMessage(input)).reply, 'complete answer');
  fetchImpl = async () => Response.json({requestId: 'fixture', status: 'failed', result: payload, error: payload.message});
  const job = await api.getChatJobStatus('fixture', 'fixture');
  assert.equal(job.status, 'failed');
  assert.equal(job.result.trace_id, payload.trace_id);
  assert.equal(job.error, payload.message);
  console.log('5 frontend compatibility checks passed (mock fetch, zero network)');
})().catch(error => { console.error(error); process.exitCode = 1; });
