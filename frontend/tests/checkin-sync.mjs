import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import vm from "node:vm";
import test from "node:test";
const ts = createRequire(import.meta.url)("typescript");
const compile = name => ts.transpileModule(readFileSync(new URL(name, import.meta.url), "utf8"), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const code = compile("../lib/checkin-sync.ts");
const deferred = () => { let resolve, reject; const promise = new Promise((a,b)=>{resolve=a;reject=b;}); return {promise,resolve,reject}; };
const flush = async () => { for(let i=0;i<12;i++) await Promise.resolve(); };
function rig() {
  let now = Date.parse("2026-12-06T15:59:59.000Z"), online=true, visible=true, next=0;
  const timers=new Map(), changes=[], saved=[], calls=[], redirects=[];
  const ctx={exports:{},Date,fetch(){assert.fail("Network is forbidden");},require(){assert.fail("No runtime imports allowed");}};
  vm.runInNewContext(code,ctx,{timeout:1000});
  const status=(patch={})=>({ok:true,user_id:"member",today:ctx.exports.taipeiCheckinDay(now),can_check_in:true,...patch});
  const ops={identity:async()=>({userId:"member"}),load:async()=>status()};
  const sync=ctx.exports.createCheckinSync({
    identity:()=>{calls.push("identity");return ops.identity();},load:uid=>{calls.push("status:"+uid);return ops.load(uid);},
    cached:()=>null,save:(uid,value)=>saved.push({uid,value}),changed:s=>changes.push(s),unauthenticated:()=>redirects.push(true),
    online:()=>online,visible:()=>visible,now:()=>now,
    setTimer:(fn,delay)=>{const id=++next;timers.set(id,{fn,at:now+delay});return id;},clearTimer:id=>timers.delete(id),
  });
  return {sync,ops,status,timers,changes,saved,calls,redirects,
    state:()=>changes.at(-1),online:v=>{online=v;},visible:v=>{visible=v;},
    move:ms=>{now+=ms;},tick:async ms=>{now+=ms; for(const [id,t] of [...timers]) if(t.at<=now){timers.delete(id);t.fn();}await flush();},
  };
}

test("initial connection failure recovers manually without any write",async()=>{
  const r=rig();r.ops.identity=async()=>{throw Error("offline");};await r.sync.refresh();
  assert.equal(r.state().loaded,true);assert.equal(r.state().syncUnavailable,true);assert.equal(r.sync.beginCheckin(),null);
  r.ops.identity=async()=>({userId:"member"});await r.sync.refresh();
  assert.equal(r.state().syncUnavailable,false);assert.equal(r.saved.length,1);assert.deepEqual(r.calls,["identity","identity","status:member"]);
});
test("offline -> online waits for the old read and ignores its stale result",async()=>{
  const r=rig(),old=deferred();r.ops.load=()=>old.promise;
  const pending=r.sync.refresh();await flush();r.online(false);r.sync.offline();
  r.online(true);r.ops.load=async()=>r.status({points:20});r.sync.resume();r.sync.resume();
  assert.equal(r.calls.filter(x=>x.startsWith("status:")).length,1);
  old.resolve(r.status({points:0}));await pending;await flush();
  assert.equal(r.state().status.points,20);assert.equal(r.saved.length,1);assert.equal(r.calls.filter(x=>x.startsWith("status:")).length,2);
});
test("Taipei midnight refreshes once, not UTC midnight and not polling",async()=>{
  const r=rig();await r.sync.refresh();assert.equal(r.state().status.today,"2026-12-06");
  await r.tick(999);assert.equal(r.calls.length,2);
  await r.tick(51);assert.equal(r.state().status.today,"2026-12-07");assert.equal(r.calls.length,4);
  await r.tick(60_000);assert.equal(r.calls.length,4);
});
test("sleeping across midnight refreshes when visible; focus/visibility coalesce",async()=>{
  const r=rig();await r.sync.refresh();r.visible(false);r.sync.pause();assert.equal(r.timers.size,0);
  await r.tick(86400000);assert.equal(r.calls.length,2);
  r.visible(true);const hold=deferred();r.ops.load=()=>hold.promise;r.sync.resume();r.sync.resume();await flush();
  assert.equal(r.calls.length,4);hold.resolve(r.status());await flush();assert.equal(r.state().status.today,"2026-12-07");
});
test("midnight during a check-in defers the read until completion; double clicks blocked",async()=>{
  const r=rig();await r.sync.refresh();const old=r.status({can_check_in:false});
  assert.equal(r.sync.beginCheckin(),"member");assert.equal(r.sync.beginCheckin(),null);
  await r.tick(1050);assert.equal(r.calls.length,2);r.sync.completeCheckin(old);await flush();
  assert.equal(r.calls.length,4);assert.equal(r.state().status.today,"2026-12-07");assert.equal(r.state().submitting,false);
});
test("uncertain write requires status refresh and never retries the write",async()=>{
  const r=rig();await r.sync.refresh();r.sync.beginCheckin();r.sync.failCheckin();
  assert.equal(r.sync.beginCheckin(),null);assert.equal(r.calls.length,2);
  r.ops.load=async()=>r.status({can_check_in:false,today_checked_in:true});await r.sync.refresh();
  assert.equal(r.sync.beginCheckin(),null);assert.equal(r.state().status.today_checked_in,true);
});
test("late previous-day read gets one follow-up; repeated bad date does not loop",async()=>{
  const r=rig(),hold=deferred(),old=r.status();r.ops.load=()=>hold.promise;
  const p=r.sync.refresh();await flush();r.move(1050);r.ops.load=async()=>old;hold.resolve(old);await p;await flush();
  assert.equal(r.calls.length,4);assert.equal(r.state().syncUnavailable,true);assert.equal(r.saved.length,0);
});
test("auth redirect and wrong-member results never expose writable old state",async()=>{
  const r=rig();r.ops.identity=async()=>null;await r.sync.refresh();assert.equal(r.redirects.length,1);assert.equal(r.state().loaded,false);
  r.ops.identity=async()=>({userId:"member"});r.ops.load=async()=>r.status({user_id:"other"});await r.sync.refresh();
  assert.equal(r.state().syncUnavailable,true);assert.equal(r.saved.length,0);
});
test("dispose removes timer and late responses cannot update or save",async()=>{
  const r=rig(),hold=deferred();r.ops.load=()=>hold.promise;const p=r.sync.refresh();await flush();r.sync.dispose();
  const count=r.changes.length;hold.resolve(r.status());await p;assert.equal(r.changes.length,count);assert.equal(r.saved.length,0);assert.equal(r.timers.size,0);
});
test("explicit refresh bypasses the status cache via the existing endpoint",async()=>{
  const calls=[],invalidated=[];
  const ctx={exports:{},URLSearchParams,AbortSignal,fetch:async(url,init)=>{calls.push({url,init});return {ok:true,json:async()=>({user_id:"member"})};},require:name=>{
    if(name==="@/lib/auth-client")return {};
    if(name==="@/lib/api-origin")return {API_ORIGIN:""};
    if(name==="@/lib/query-cache")return {invalidateQuery:key=>invalidated.push(key),queryCached:(_key,loader)=>loader()};
    assert.fail("Unexpected import "+name);
  }};
  vm.runInNewContext(compile("../lib/checkin-api.ts"),ctx,{timeout:1000});
  await ctx.exports.getCheckinStatus(" member ",{force:true});
  assert.deepEqual(invalidated,["checkin:status:member"]);assert.equal(calls.length,1);assert.equal(calls[0].url,"/api/checkin/status?user_id=member");assert.equal(calls[0].init.method,"GET");
});
test("page wires recovery events and the refresh control, then cleans them up",async()=>{
  const events=new Map(),removed=[],effects=[],calls=[];let coordinator;
  const hooks={useState:value=>[value,()=>{}],useRef:value=>({current:value}),useEffect:fn=>effects.push(fn)};
  const ctx={exports:{},console,window:{addEventListener:(n,fn)=>events.set(n,fn),removeEventListener:(n,fn)=>removed.push([n,fn])},document:{hidden:false,addEventListener:(n,fn)=>events.set(n,fn),removeEventListener:(n,fn)=>removed.push([n,fn])},navigator:{onLine:true},require:name=>{
    if(name==="react")return hooks;
    if(name==="react/jsx-runtime")return {jsx:(type,props)=>({type,props}),jsxs:(type,props)=>({type,props})};
    if(name==="next/navigation")return {useRouter:()=>({replace:()=>{}})};
    if(name==="@/lib/checkin-sync")return {initialCheckinSyncState:{loaded:true,refreshing:false,submitting:false,syncUnavailable:true},createCheckinSync:()=>coordinator={refresh:()=>calls.push("refresh"),resume:()=>calls.push("resume"),offline:()=>calls.push("offline"),pause:()=>calls.push("pause"),dispose:()=>calls.push("dispose")}};
    if(name==="@/lib/checkin-api")return {};
    if(name==="@/lib/auth-client"||name==="@/lib/storage"||name.endsWith(".css"))return {};
    if(name==="@/components/PageHeader")return {PageHeader:"header"};
    assert.fail("Unexpected import "+name);
  }};
  vm.runInNewContext(compile("../app/daily-checkin/page.tsx"),ctx,{timeout:1000});
  const tree=ctx.exports.default();const cleanup=effects[0]();
  function find(node){if(!node||typeof node!=="object")return null;if(node.type==="button"&&node.props.children==="重新整理狀態")return node;const children=node.props?.children;for(const child of [children].flat(Infinity)){const result=find(child);if(result)return result;}return null;}
  const button=find(tree);assert.ok(button);button.props.onClick();events.get("online")();events.get("focus")();events.get("offline")();ctx.document.hidden=true;events.get("visibilitychange")();
  cleanup();assert.deepEqual(calls,["refresh","refresh","resume","resume","offline","pause","dispose"]);assert.equal(removed.length,4);
  for(const [name,fn] of removed)assert.equal(events.get(name),fn);
});
