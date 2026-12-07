// Exercise the real response parser/messages in isolation; never load the page or fetch.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';

const source = fs.readFileSync(new URL('../app/knowledge-map/page.tsx', import.meta.url), 'utf8');
const ast = ts.createSourceFile('page.tsx', source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const names = new Set(['KnowledgeMapRequestError', 'requestFailure', 'friendlyError', 'friendlyErrorTitle']);
const declarations = ast.statements.filter(n => n.name && names.has(n.name.text));
assert.equal(declarations.length, names.size);
const code = ts.transpileModule(declarations.map(n => n.getText(ast)).join('\n'), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
const context = vm.createContext({ Error, exports: {}, fetch() { assert.fail('Network forbidden'); } });
vm.runInContext(code + '\nexports.api={requestFailure,friendlyError,friendlyErrorTitle};', context, { timeout: 1000 });
const api = context.exports.api;
const choices = ['凹陷型痘疤', '凸起型痘疤'];
const error = await api.requestFailure({ status: 422, json: async () => ({ detail: {
  code: 'knowledge_query_needs_selection', suggestions: choices, query: '痘疤',
} }) });
assert.equal(error.code, 'knowledge_query_needs_selection');
assert.deepEqual(Array.from(error.suggestions), choices);
assert.match(api.friendlyErrorTitle(error.status, error.code), /哪個主題/);
assert.match(api.friendlyError(error.status, error.code), /選擇/);
const unavailable = await api.requestFailure({ status: 503, json: async () => ({ detail: 'knowledge_query_interpreter_unavailable' }) });
assert.equal(unavailable.code, 'knowledge_query_interpreter_unavailable');
assert.match(api.friendlyError(503, unavailable.code), /暫時無法使用/);
console.log('PASS: selection response preserves choices; unavailable parser is not missing data (2 cases)');
