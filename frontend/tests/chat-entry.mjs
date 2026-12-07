import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const ts = createRequire(import.meta.url)('typescript');
const code = ts.transpileModule(readFileSync(new URL('../lib/chat-entry.ts', import.meta.url), 'utf8'), {compilerOptions: {module: ts.ModuleKind.CommonJS}}).outputText;
function reload() { const ctx={exports:{}}; vm.runInNewContext(code,ctx); return ctx.exports.claimChatEntry; }
function storage() { const m=new Map(); return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,v)}; }
test('remount and stale entry URL cannot submit the same conversation again',()=>{
 const s=storage(); assert.equal(reload()(s,'user','chat','entry'),true);
 assert.equal(reload()(s,'user','chat','entry'),false);
 assert.equal(reload()(s,'user','chat','different stale message'),false);
});
test('a new conversation and another user can each submit once',()=>{
 const s=storage(), claim=reload(); assert.equal(claim(s,'a','one','text'),true);
 assert.equal(claim(s,'a','two','text'),true); assert.equal(claim(s,'b','one','text'),true);
});
test('unavailable storage cannot trigger unprotected automatic requests',()=>{
 assert.equal(reload()({getItem(){throw Error('unavailable')}},'a','one','text'),false);
});

test('homepage entry waits for the exact member and conversation to finish loading',()=>{
 const ctx={exports:{}}; vm.runInNewContext(code,ctx);
 const ready={userId:'member-a',conversationId:'chat-new',historyLoaded:true,
  loadedConversationId:'chat-new',loadedHistoryKey:'member-a:chat-new',
  chatHistoryKey:'member-a:chat-new',newConversationRequested:false,generationActive:false};
 const canSend=ctx.exports.canSendChatEntry;
 assert.equal(canSend(ready),true);
 for (const stale of [{userId:''},{conversationId:''},{historyLoaded:false},
  {loadedConversationId:'chat-old'},{loadedHistoryKey:'member-b:chat-new'},
  {newConversationRequested:true},{generationActive:true}]) {
  assert.equal(canSend({...ready,...stale}),false,JSON.stringify(stale));
 }
 const hook=readFileSync(new URL('../hooks/use-chat-session.tsx',import.meta.url),'utf8');
 const section=hook.slice(hook.indexOf('Initial Message'),hook.indexOf('async function handleSubmit'));
 assert.ok(section.indexOf('canSendChatEntry(')>=0);
 assert.ok(section.indexOf('canSendChatEntry(')<section.indexOf('claimChatEntry('));
 assert.ok(section.includes('loadedHistoryKey'));
});

test('quiz result restoration mounts without a draft and waits for the exact conversation owner',()=>{
 const source=readFileSync(new URL('../hooks/use-chat-session.tsx',import.meta.url),'utf8');
 const marker=source.indexOf('// Completed attempts have no draft.');assert.ok(marker>0);
 const start=source.lastIndexOf('  useEffect(() => {',marker);
 const end=source.indexOf('  /* ===',marker);
 const ready={historyLoaded:true,flow:'customer_quiz',quizMode:null,userId:'member-a',newConversationRequested:false,
  conversationId:'chat-a',loadedConversationId:'chat-a',loadedHistoryKey:'member-a:chat-a',chatHistoryKey:'member-a:chat-a'};
 const run=overrides=>{
  const changes=[];
  vm.runInNewContext(source.slice(start,end),{...ready,...overrides,useEffect:fn=>fn(),
   setShowCustomerQuiz:v=>changes.push(['visible',v]),setQuizCompleted:v=>changes.push(['completed',v])},{timeout:1000});
  return changes;
 };
 assert.deepEqual(run({}),[['visible',true],['completed',false]]);
 for(const state of [{flow:'product_search'},{userId:''},{newConversationRequested:true},{historyLoaded:false},
  {loadedConversationId:'old'},{loadedHistoryKey:'other:chat-a'}])assert.deepEqual(run(state),[]);
});
