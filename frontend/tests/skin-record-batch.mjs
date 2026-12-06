import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {createHash, randomUUID} from "node:crypto";
import vm from "node:vm";
import test from "node:test";
const ts=createRequire(import.meta.url)("typescript");
const code=ts.transpileModule(readFileSync(new URL("../lib/skin-record-batch.ts",import.meta.url),"utf8"),{
  compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},
}).outputText;
function rig(shared=new Map()) {
  const ctx={exports:{},require(){assert.fail("Unexpected import");},fetch(){assert.fail("Network forbidden");}};
  vm.runInNewContext(code,ctx,{timeout:1000});
  const calls=[],progress=[];
  const ops={send:async input=>({ok:true,request_id:input.requestId,record_id:randomUUID()})};
  const deps={checkSupport:async()=>{},storage:()=>({getItem:k=>shared.get(k)??null,setItem:(k,v)=>shared.set(k,v)}),
    uuid:randomUUID,digest:async v=>createHash("sha256").update(v).digest("hex"),
    send:async input=>{calls.push(input);return ops.send(input);}};
  const saver=ctx.exports.createSkinRecordBatchSaver(deps);
  return {calls,progress,ops,deps,shared,saver,
    save:(inputs=records,owner="owner",session="session")=>saver.save(owner,session,inputs,p=>progress.push(p)),
    states:()=>Array.from(progress.at(-1),p=>p.state)};
}
const records=["額頭","鼻翼","左臉頰"].map(region=>({recordDate:"2026-12-06",region,conditions:["乾燥"],severity:2,notes:"private-health-note"}));
test("partial failure stops; retry skips confirmed writes and reuses uncertain key",async()=>{
  const r=rig();const normal=r.ops.send;
  r.ops.send=async i=>{if(i.region==="鼻翼")throw Error("timeout");return normal(i);};
  await assert.rejects(r.save());assert.deepEqual(r.states(),["saved","unconfirmed","pending"]);
  assert.equal(r.calls.length,2);const key=r.calls[1].requestId;
  r.ops.send=normal;await r.save();assert.equal(r.calls.length,4);
  assert.equal(r.calls[2].requestId,key);assert.equal(r.calls[2].region,"鼻翼");
  assert.deepEqual(r.states(),["saved","saved","saved"]);
});
test("lost response after commit and reload reuse the same key",async()=>{
  const stored=new Map(),db=new Map();let lose=true;
  const send=async i=>{if(!db.has(i.requestId))db.set(i.requestId,randomUUID());
    if(lose){lose=false;throw Error("response lost");}
    return {ok:true,request_id:i.requestId,record_id:db.get(i.requestId)};};
  const first=rig(stored);first.ops.send=send;await assert.rejects(first.save([records[0]]));
  const next=rig(stored);next.ops.send=send;await next.save([records[0]]);
  assert.equal(db.size,1);assert.equal(first.calls[0].requestId,next.calls[0].requestId);
});
test("double click is single flight, sequential and snapshots input",async()=>{
  const r=rig();let finish;
  r.ops.send=i=>new Promise(resolve=>{finish=()=>resolve({ok:true,request_id:i.requestId,record_id:randomUUID()});});
  const input=[{...records[0],conditions:["乾燥"]}];const pending=r.save(input);
  input[0].conditions[0]="泛紅";
  assert.equal(await r.save(),null);
  for(let i=0;i<12;i++)await Promise.resolve();
  assert.equal(r.calls.length,1);assert.equal(r.calls[0].conditions[0],"乾燥");finish();await pending;
});
test("distinct subregions, payload changes, owners and sessions get separate keys",async()=>{
  const r=rig();await r.save([records[0],records[1]]);
  await r.save([{...records[0],severity:3}]);
  await r.save([records[0]],"different-owner");await r.save([records[0]],"owner","new-session");
  assert.equal(new Set(r.calls.map(x=>x.requestId)).size,5);
});
test("storage unavailable or corrupt blocks all writes before first POST",async()=>{
  const r=rig();let writes=0;const storage=new Map();
  r.deps.storage=()=>({getItem:k=>storage.get(k)??null,setItem:(k,v)=>{if(++writes===2)throw Error("quota");storage.set(k,v);}});
  await assert.rejects(r.save());assert.equal(r.calls.length,0);assert.equal(writes,2);
  const c=rig();c.deps.storage=()=>({getItem:()=>"bad-key",setItem:()=>{}});
  await assert.rejects(c.save());assert.equal(c.calls.length,0);
});
test("malformed acknowledgement is not success and does not continue",async()=>{
  const r=rig();r.ops.send=async()=>({ok:true,record_id:randomUUID()});
  await assert.rejects(r.save());assert.equal(r.calls.length,1);
  assert.deepEqual(r.states(),["unconfirmed","pending","pending"]);
});
test("journal stores only hashes and opaque IDs, not clinical input",async()=>{
  const r=rig();await r.save();const stored=JSON.stringify([...r.shared]);
  assert.equal(stored.includes("private-health-note"),false);
  assert.equal(stored.includes("乾燥"),false);assert.equal(stored.includes("額頭"),false);
});

test("old backend is rejected before any POST",async()=>{
  const r=rig();r.deps.checkSupport=async()=>{throw Error("unsupported");};
  await assert.rejects(r.save());assert.equal(r.calls.length,0);assert.equal(r.shared.size,3);
  assert.deepEqual(r.states(),["pending","pending","pending"]);
});
test("real API adapter rejects legacy capability response and forwards keyed writes",async()=>{
  const requests=[];let response={ok:true,records:[]};
  const batch={exports:{}};vm.runInNewContext(code,batch,{timeout:1000});
  const apiCode=ts.transpileModule(readFileSync(new URL("../lib/skin-tracking-api.ts",import.meta.url),"utf8"),{
    compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS},
  }).outputText;
  const api={exports:{},URLSearchParams,require(name){
    if(name==="@/lib/skin-record-batch")return batch.exports;
    if(name==="@/lib/api-origin")return {API_ORIGIN:"http://offline.invalid"};
    if(name==="@/lib/query-cache")return {invalidateQuery(){},queryCached(){assert.fail("Unexpected query");}};
    if(name==="@/lib/fetch-with-body-deadline")return {
      RequestDeadlineExceeded:class extends Error{},
      fetchWithBodyDeadline:async(url,init)=>{requests.push({url,init});return {ok:true,json:async()=>response};},
    };
    assert.fail("Unexpected import: "+name);
  }};
  vm.runInNewContext(apiCode,api,{timeout:1000});
  await assert.rejects(api.exports.assertSkinRecordRetrySupport("owner"),/尚未完成更新/);
  assert.equal(requests.length,1);assert.match(requests[0].url,/capabilities_only=true/);
  response={ok:true,user_id:"different",capabilities:{idempotent_create:true}};
  await assert.rejects(api.exports.assertSkinRecordRetrySupport("owner"),e=>e.status===403);
  response={ok:true,user_id:"owner",capabilities:{idempotent_create:true}};
  await api.exports.assertSkinRecordRetrySupport("owner");
  const requestId=randomUUID();await api.exports.createSkinRecord({...records[0],requestId,userId:"owner"});
  const body=JSON.parse(requests.at(-1).init.body);
  assert.equal(body.request_id,requestId);assert.equal(body.user_id,"owner");
  assert.equal(requests.at(-1).init.credentials,"include");
});

test("retry capability failure retains already confirmed success",async()=>{
  const r=rig(),normal=r.ops.send;
  r.ops.send=async i=>{if(i.region==="鼻翼")throw Error("timeout");return normal(i);};
  await assert.rejects(r.save());const count=r.calls.length;
  r.deps.checkSupport=async()=>{throw Error("capability unavailable");};
  await assert.rejects(r.save());assert.equal(r.calls.length,count);
  assert.deepEqual(r.states(),["saved","unconfirmed","pending"]);
});
