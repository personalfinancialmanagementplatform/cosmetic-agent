import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import vm from "node:vm";
import test from "node:test";
const require=createRequire(import.meta.url),ts=require("typescript");
const compile=path=>ts.transpileModule(readFileSync(new URL(path,import.meta.url),"utf8"),{
 compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX},
}).outputText;
const FixedDate=class extends Date {constructor(...args){super(...(args.length?args:["2026-12-06T04:00:00Z"]));}};
const periodContext={exports:{},Date:FixedDate,Intl,require:name=>name==="date-fns"?require(name):{calendarDay:(date,offset)=>{const d=new Date(date+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10);}}};
vm.runInNewContext(compile("../lib/skin-report-period.ts"),periodContext,{timeout:1000});
const component=compile("../components/SkinReportDetailPage.tsx");
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
const report={eligibility:{},report:null,records:[{date:"2026-12-06",zone:"t_zone"},{date:"2026-11-20",zone:"chin"}]};
const recommendation=name=>({basis:name,products:[{id:name}],excluded_ingredients:[]});
function rig(mode="history") {
 const slots=[],effects=[],pending=[],calls=[],navigation=[];let cursor=0,dirty=true,tree,disposed=false;
 const depsEqual=(a,b)=>a&&b&&a.length===b.length&&a.every((v,i)=>Object.is(v,b[i]));
 const hooks={
  useState(initial){const i=cursor++;if(!(i in slots))slots[i]=typeof initial==="function"?initial():initial;return [slots[i],value=>{const next=typeof value==="function"?value(slots[i]):value;if(!Object.is(next,slots[i])){slots[i]=next;dirty=true;}}];},
  useRef(initial){const i=cursor++;return slots[i]??=( {current:initial} );},
  useMemo(fn,deps){const i=cursor++;if(!slots[i]||!depsEqual(slots[i].deps,deps))slots[i]={deps,value:fn()};return slots[i].value;},
  useEffect(fn,deps){const i=cursor++;if(!effects[i]||!depsEqual(effects[i].deps,deps))pending.push(()=>{effects[i]?.cleanup?.();effects[i]={deps,cleanup:fn()};});},
 };
 class ApiError extends Error {constructor(status){super("fixture error");this.status=status;}}
 const ops={identity:async()=>({userId:"member"}),report:async()=>report,recommend:async()=>recommendation("current"),analysis:async()=>({status:"ai",summary:{headline:"觀察",detail:"解讀"},observations:[],actions:[],follow_up:{items:[]}})};
 const router={replace:path=>navigation.push(path)};
 const context={exports:{},URL,URLSearchParams,AbortController,Date,window:{location:{search:"",href:"http://localhost:3000/skin-report/care"},history:{replaceState(){}}},fetch(){assert.fail("Network forbidden");},require:name=>{
  if(name==="react")return hooks;
  if(name==="react/jsx-runtime")return {jsx:(type,props)=>({type,props}),jsxs:(type,props)=>({type,props})};
  if(name==="next/link")return {default:"a"};
  if(name==="next/navigation")return {useRouter:()=>router};
  if(name==="@/lib/skin-report-period")return periodContext.exports;
  if(name==="date-fns")return require(name);
  if(name==="@/components/Icon")return {Icon:"Icon"};
  if(name==="@/components/OverallSkinDiary")return {OverallSkinDiary:"Diary"};
  if(name==="@/components/SkinWellnessReport")return {SkinWellnessReport:"Wellness"};
  if(name==="@/lib/auth-client")return {getCurrentAuthIdentity:options=>{calls.push({kind:"identity",options});return ops.identity();}};
  if(name==="@/lib/skin-tracking-api")return {
   SkinTrackingApiError:ApiError,
   getCurrentSkinReport:(...args)=>{calls.push({kind:"report",args});return ops.report(...args);},
   getSkinReportRecommendations:(...args)=>{calls.push({kind:"recommend",args});return ops.recommend(...args);},
  };
  if(name==="@/lib/weekly-analysis-api")return {getWeeklySkinAnalysis(...args){calls.push({kind:"analysis",args});return ops.analysis(...args);}};
  if(name==="@/lib/skin-report")return {buildHistoryRecords:r=>r,buildSelectedRangeCareTips:()=>[]};
  assert.fail("Unexpected import: "+name);
 }};
 vm.runInNewContext(component,context,{timeout:1000});
 function render(){if(disposed)return;let count=0;do{assert.ok(++count<25,"render loop");dirty=false;cursor=0;tree=context.exports.SkinReportDetailPage({mode});while(pending.length)pending.shift()();}while(dirty);}
 const nodes=n=>!n||typeof n!=="object"?[]:[n,...[n.props?.children].flat(Infinity).flatMap(nodes)];
 const text=n=>typeof n==="string"?n:n&&typeof n==="object"?[n.props?.children].flat(Infinity).map(text).join(""):"";
 const child=type=>nodes(tree).find(n=>n.type===type);
 async function flush(){for(let i=0;i<18;i++){await Promise.resolve();if(dirty)render();}}
 return {ops,calls,navigation,ApiError,render,flush,child,text:()=>text(tree),
  retry(){const b=nodes(tree).find(n=>n.type==="button"&&text(n)==="重新讀取膚況資料");assert.ok(b);b.props.onClick();b.props.onClick();render();},
  mode:v=>{mode=v;dirty=true;render();},
  unmount(){disposed=true;for(const effect of effects)effect?.cleanup?.();},
 };
}
test("signed-out history redirects to login and never creates a guest or fetches reports",async()=>{
 const r=rig();r.ops.identity=async()=>null;r.render();await r.flush();
 assert.deepEqual(r.navigation,["/login?next=%2Fskin-report%2Fhistory"]);assert.deepEqual(r.calls.map(c=>c.kind),["identity"]);
});
test("failed report read can retry once; double click coalesces and forces fresh scoped read",async()=>{
 const r=rig();r.ops.report=async()=>{throw Error("offline");};r.render();await r.flush();assert.match(r.text(),/重新讀取膚況資料/);
 r.ops.report=async()=>report;r.retry();await r.flush();assert.ok(r.child("Diary"));
 const reads=r.calls.filter(c=>c.kind==="report");assert.equal(reads.length,2);assert.equal(reads[1].args[3].force,true);
 assert.equal(r.calls.filter(c=>c.kind==="identity")[1].options.force,true);
});
test("expired membership response redirects without exposing a generic retry loop",async()=>{
 const r=rig("care");r.ops.report=async()=>{throw new r.ApiError(401);};r.render();await r.flush();
 assert.deepEqual(r.navigation,["/login?next=%2Fskin-report%2Fcare"]);assert.equal(r.calls.filter(c=>c.kind==="recommend").length,0);
});
test("unmounted identity lookup cannot start another report request",async()=>{
 const r=rig(),id=deferred();r.ops.identity=()=>id.promise;r.render();r.unmount();id.resolve({userId:"old"});await r.flush();
 assert.equal(r.calls.length,1);
});
test("mode change retires a late old report and does not overwrite the current view",async()=>{
 const r=rig(),old=deferred();r.ops.report=()=>old.promise;r.render();await r.flush();
 r.ops.report=async()=>report;r.mode("care");await r.flush();old.resolve({...report,records:[]});await r.flush();
 assert.equal(r.child("Wellness").props.records.length,2);
});
test("history loads records without requesting products or model analysis",async()=>{
 const r=rig();r.render();await r.flush();assert.ok(r.child("Diary"));assert.deepEqual(r.calls.map(c=>c.kind),["identity","report"]);
});
test("manual report cache refresh leaves other member cache intact",async()=>{
 const cache={exports:{},Date};vm.runInNewContext(compile("../lib/query-cache.ts"),cache,{timeout:1000});
 let count=0;
 const context={exports:{},URLSearchParams,require:name=>{
  if(name==="@/lib/api-origin")return {API_ORIGIN:""};
  if(name==="@/lib/skin-record-batch")return {SkinSaveUnsupportedError:class extends Error{}};
  if(name==="@/lib/query-cache")return cache.exports;
  if(name==="@/lib/fetch-with-body-deadline")return {RequestDeadlineExceeded:class extends Error{},fetchWithBodyDeadline:async()=>({ok:true,json:async()=>({sequence:++count})})};
  assert.fail(name);
 }};vm.runInNewContext(compile("../lib/skin-tracking-api.ts"),context,{timeout:1000});
 const api=context.exports;await api.getCurrentSkinReport(35,undefined,"A");const b=await api.getCurrentSkinReport(35,undefined,"B");
 await api.getCurrentSkinReport(35,undefined,"A");assert.equal(count,2);
 await api.getCurrentSkinReport(35,undefined,"A",{force:true});assert.equal(count,3);
 assert.equal(await api.getCurrentSkinReport(35,undefined,"B"),b);assert.equal(count,3);
});

test("empty report does not request product search",async()=>{
 const r=rig("care");r.ops.report=async()=>({...report,records:[]});
 r.render();await r.flush();assert.equal(r.calls.filter(c=>c.kind==="recommend").length,0);
});

test("report ranges end today in Taipei, including empty today and legacy past-date URLs",async()=>{
 const r=rig("care");r.ops.report=async()=>({...report,records:[{date:"2026-12-05",zone:"chin"}]});
 r.render();await r.flush();const current=r.child("Wellness").props.range;
 assert.equal(require("date-fns").format(current.to,"yyyy-MM-dd"),"2026-12-06");
 for(const days of [7,14,30]){
  const range=periodContext.exports.reportRange(days,"2026-12-06");
  assert.equal(require("date-fns").differenceInCalendarDays(range.to,range.from)+1,days);
 }
 assert.equal(periodContext.exports.reportToday(new Date("2026-12-05T16:01:00Z")),"2026-12-06");
 assert.equal(periodContext.exports.reportPeriodDays(periodContext.exports.reportRange(999)),7);
});


test("care requests only AI interpretation and never product search",async()=>{
 const r=rig("care");r.render();await r.flush();
 assert.deepEqual(r.calls.map(c=>c.kind),["identity","report","analysis"]);
 assert.equal(r.child("Wellness").props.recommendations,null);
 r.render();await r.flush();assert.equal(r.calls.filter(c=>c.kind==="analysis").length,1);
});
test("late interpretation from a previous range cannot replace current analysis",async()=>{
 const r=rig("care"),first=deferred(),second=deferred();let n=0;r.ops.analysis=()=>++n===1?first.promise:second.promise;
 r.render();await r.flush();
 r.child("Wellness").props.onRangeChange({from:new Date("2026-11-23T12:00:00"),to:new Date("2026-12-06T12:00:00")});r.render();await r.flush();
 first.resolve({status:"ai",summary:{headline:"old"}});await r.flush();assert.equal(r.child("Wellness").props.analysis,undefined);
 second.resolve({status:"ai",summary:{headline:"new"}});await r.flush();assert.equal(r.child("Wellness").props.analysis.summary.headline,"new");
 assert.equal(r.calls.filter(c=>c.kind==="recommend").length,0);
});
test("failed interpretation keeps record summary and does not retry or search products",async()=>{
 const r=rig("care");r.ops.analysis=async()=>{throw Error("offline");};r.render();await r.flush();
 assert.match(r.child("Wellness").props.analysisError,/暫時無法取得/);
 r.render();await r.flush();assert.deepEqual(r.calls.map(c=>c.kind),["identity","report","analysis"]);
});
