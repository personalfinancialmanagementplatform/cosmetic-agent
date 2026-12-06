import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const ts=createRequire(import.meta.url)('typescript');
const compile=file=>ts.transpileModule(readFileSync(new URL(file,import.meta.url),'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
const authCode=compile('../lib/auth-client.ts'),cacheCode=compile('../lib/query-cache.ts');
const deferred=()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};};
const response=id=>({ok:true,status:200,json:async()=>({account:{user_id:id,display_name:id}})});
const flush=async()=>{for(let i=0;i<8;i++)await Promise.resolve();};
function rig(){
 const queue=[],calls=[],events=new Map(),channels=[],session=new Map(),local=new Map();
 const storage=map=>({get length(){return map.size;},key:i=>[...map.keys()][i]??null,removeItem:k=>map.delete(k),setItem:(k,v)=>map.set(k,v)});
 const cache={exports:{}};vm.runInNewContext(cacheCode,cache,{timeout:1000});
 class Channel{constructor(){this.listeners=new Map();channels.push(this);}addEventListener(n,f){this.listeners.set(n,f);}removeEventListener(n,f){assert.equal(this.listeners.get(n),f);this.listeners.delete(n);}close(){this.closed=true;}postMessage(){} }
 const ctx={exports:{},AbortSignal,Date,BroadcastChannel:Channel,window:{localStorage:storage(local),sessionStorage:storage(session),addEventListener:(n,f)=>events.set(n,f),removeEventListener:(n,f)=>{assert.equal(events.get(n),f);events.delete(n);}},require:name=>{
  if(name==='@/lib/api-origin')return {browserMemberAuthUrl:path=>'/member-auth'+path};
  if(name==='@/lib/query-cache')return cache.exports;
  assert.fail('Unexpected import '+name);
 },fetch:async(url,init)=>{calls.push({url,init});assert.ok(queue.length,'Unexpected network call');return await queue.shift();}};
 vm.runInNewContext(authCode,ctx,{timeout:1000});
 return {api:ctx.exports,cache:cache.exports,queue,calls,events,channels,session};
}

test('invalidated session read cannot restore an old identity',async()=>{
 const r=rig(),old=deferred();r.queue.push(old.promise);const p=r.api.getCurrentAuthIdentity();
 r.api.invalidateAuthIdentity();old.resolve(response('old'));assert.equal(await p,null);
 r.queue.push(response('new'));assert.equal((await r.api.getCurrentAuthIdentity()).userId,'new');assert.equal(r.calls.length,2);
});
test('late JSON body cannot overwrite the new member cache',async()=>{
 const r=rig(),body=deferred();r.queue.push({ok:true,status:200,json:()=>body.promise});const p=r.api.getCurrentAuthIdentity();await flush();
 r.api.invalidateAuthIdentity();r.queue.push(response('new'));await r.api.getCurrentAuthIdentity();
 body.resolve({account:{user_id:'old'}});assert.equal((await p).userId,'new');
 assert.equal((await r.api.getCurrentAuthIdentity()).userId,'new');assert.equal(r.calls.length,2);
});
test('retired read cleanup does not discard the new in-flight request',async()=>{
 const r=rig(),old=deferred(),fresh=deferred();r.queue.push(old.promise);const p=r.api.getCurrentAuthIdentity();r.api.invalidateAuthIdentity();
 r.queue.push(fresh.promise);const next=r.api.getCurrentAuthIdentity();old.resolve(response('old'));assert.equal(await p,null);
 const joined=r.api.getCurrentAuthIdentity();assert.equal(r.calls.length,2);fresh.resolve(response('new'));
 assert.equal((await next).userId,'new');assert.equal((await joined).userId,'new');
});
test('logout retires cached and pending member reads without resending requests',async()=>{
 const r=rig(),old=deferred();await r.cache.queryCached('report:self',async()=> 'old cached');
 const p=r.cache.queryCached('profile:old',()=>old.promise);r.queue.push({ok:true,status:200});await r.api.logoutCurrentSession();old.resolve('old pending');await p;
 assert.equal(await r.cache.queryCached('report:self',async()=> 'new cached'),'new cached');
 assert.equal(await r.cache.queryCached('profile:old',async()=> 'new pending'),'new pending');
 assert.equal(r.calls.length,1);assert.equal(r.calls[0].init.method,'POST');
});
test('member change clears report cache but same-member refresh keeps it',async()=>{
 const r=rig();r.queue.push(response('one'));await r.api.getCurrentAuthIdentity();await r.cache.queryCached('report:self',async()=> 'private one');
 r.queue.push(response('one'));await r.api.getCurrentAuthIdentity({force:true});
 assert.equal(await r.cache.queryCached('report:self',async()=>assert.fail('same member should reuse cache')),'private one');
 r.session.set('blink-checkin-status:one','old');r.queue.push(response('two'));await r.api.getCurrentAuthIdentity({force:true});
 assert.equal(await r.cache.queryCached('report:self',async()=> 'private two'),'private two');assert.equal(r.session.size,0);
});
test('cross-tab logout clears identity and private caches before callback and cleans listeners',async()=>{
 const r=rig();r.queue.push(response('one'));await r.api.getCurrentAuthIdentity();await r.cache.queryCached('report:self',async()=> 'private one');
 let notified=0;const stop=r.api.subscribeToLogout(()=>{notified++;assert.equal(r.session.size,0);});
 r.session.set('blink-checkin-status:one','old');r.events.get('storage')({key:'unrelated'});assert.equal(notified,0);
 r.events.get('storage')({key:'blink_auth_event'});assert.equal(notified,1);
 assert.equal(await r.cache.queryCached('report:self',async()=> 'cleared'),'cleared');
 r.channels[0].listeners.get('message')({data:{type:'other'}});assert.equal(notified,1);
 r.channels[0].listeners.get('message')({data:{type:'logout'}});assert.equal(notified,2);
 r.queue.push({status:401});assert.equal(await r.api.getCurrentAuthIdentity(),null);stop();assert.equal(r.events.size,0);assert.equal(r.channels[0].closed,true);
});
test('failed session refresh is not treated as logout and does not retry',async()=>{
 const r=rig();r.queue.push(response('one'));await r.api.getCurrentAuthIdentity();await r.cache.queryCached('report:self',async()=> 'private one');
 r.queue.push({ok:false,status:503});await assert.rejects(r.api.getCurrentAuthIdentity({force:true}),/Unable/);
 assert.equal((await r.api.getCurrentAuthIdentity()).userId,'one');assert.equal(await r.cache.queryCached('report:self',async()=>assert.fail('must retain cache on outage')),'private one');assert.equal(r.calls.length,2);
});
