import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const require=createRequire(import.meta.url),ts=require('typescript');
const code=path=>ts.transpileModule(readFileSync(new URL(path,import.meta.url),'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;
const profileCode=code('../app/profile/page.tsx'),quizCode=code('../components/CustomerQuiz.tsx');
const defer=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return{promise,resolve,reject};};
const questions=[{id:'q1',question:'第一題',options:[{id:'a',label:'選項 A'},{id:'b',label:'選項 B'}]},{id:'q2',question:'第二題',options:[{id:'c',label:'選項 C'}]}];
const completed={ok:true,quiz_result_id:'attempt-1',primary_type:'price_sensitive',scores:{},confidence:0.8};
function rig(kind, storage=new Map(), props={}) {
 const slots=[],effects=[],pending=[],calls=[];let cursor=0,dirty=true,tree,disposed=false;
 const same=(a,b)=>a&&b&&a.length===b.length&&a.every((v,i)=>Object.is(v,b[i]));
 const hooks={
  useState(v){const i=cursor++;if(!(i in slots))slots[i]=typeof v==='function'?v():v;return[slots[i],v=>{const n=typeof v==='function'?v(slots[i]):v;if(!Object.is(n,slots[i])){slots[i]=n;dirty=true;}}];},
  useRef(v){const i=cursor++;return slots[i]??={current:v};},
  useMemo(fn,deps){const i=cursor++;if(!slots[i]||!same(slots[i].deps,deps))slots[i]={deps,value:fn()};return slots[i].value;},
  useEffect(fn,deps){const i=cursor++;if(!effects[i]||!same(effects[i].deps,deps))pending.push(()=>{effects[i]?.cleanup?.();effects[i]={deps,cleanup:fn()};});},
 };
 const ops={account:async()=>({user_id:'member',username:'fixture',email:'',providers:[]}),profile:async()=>({name:'server',email:'',allergens:[]}),save:async p=>p,identity:async()=>'member',questions:async()=>questions,latest:async()=>({ok:true,has_completed:false,result:null}),submit:async()=>completed};
 const op=(name,...args)=>{calls.push({name,args});return ops[name](...args);};
 const router={replace:path=>calls.push({name:'navigate',args:[path]}),push(){}};
 const storageAPI={readSession:(key,fallback)=>storage.get(key)??fallback,writeSession:(key,value)=>storage.set(key,structuredClone(value)),removeSession:key=>storage.delete(key),bindUnsavedChangesGuard:()=>()=>{}};
 const events={addEventListener(){},removeEventListener(){}};
 const context={exports:{},crypto:webcrypto,console:{warn(){},error(){}},URL,Event,window:{...events,location:{href:'http://localhost:3000/profile',origin:'http://localhost:3000'},dispatchEvent(){}},document:events,fetch(){assert.fail('Network forbidden');},require:name=>{
  if(name==='react')return hooks;
  if(name==='react/jsx-runtime')return {jsx:(type,props)=>({type,props}),jsxs:(type,props)=>({type,props})};
  if(name==='next/navigation')return {useRouter:()=>router};
  if(name==='next/link')return {default:'a'};
  if(name==='@/lib/api')return {getProfile:(...args)=>op('profile',...args),saveProfile:(...args)=>op('save',...args)};
  if(name==='@/lib/account-api')return {getAccountSecurity:()=>op('account')};
  if(name==='@/lib/checkin-api')return {getOrCreateCheckinUserId:()=>op('identity')};
  if(name==='@/lib/quiz-api')return {getLatestQuizResult:(...args)=>op('latest',...args),getQuizQuestions:()=>op('questions'),submitQuiz:(...args)=>op('submit',...args)};
  if(name==='@/lib/storage')return storageAPI;
  if(name.startsWith('@/components/')){const n=name.split('/').at(-1);return {[n]:n};}
  assert.fail('Unexpected dependency '+name);
 }};
 vm.runInNewContext(kind==='profile'?profileCode:quizCode,context,{timeout:1000});
 const nodes=n=>!n||typeof n!=='object'?[]:[n,...[n.props?.children].flat(Infinity).flatMap(nodes)];
 const text=n=>typeof n==='string'?n:n&&typeof n==='object'&&n.type!=='style'?[n.props?.children].flat(Infinity).map(text).join(''):'';
 function render(){if(disposed)return;let n=0;do{assert.ok(++n<25);dirty=false;cursor=0;tree=context.exports.default(props);while(pending.length)pending.shift()();}while(dirty);}
 async function flush(){for(let i=0;i<25;i++){await Promise.resolve();if(dirty)render();}}
 const button=label=>{const b=nodes(tree).find(n=>n.type==='button'&&text(n).includes(label));assert.ok(b,'button '+label+' in '+text(tree));return b;};
 return {ops,calls,storage,render,flush,text:()=>text(tree),button,
  click(label,twice=false){const b=button(label);assert.ok(!b.props.disabled);b.props.onClick();if(twice)b.props.onClick();render();},
  input(value,next){const n=nodes(tree).find(n=>n.type==='input'&&n.props.value===value);assert.ok(n,'input '+value);n.props.onChange({target:{value:next}});render();},
  unmount(){disposed=true;for(const e of effects)e?.cleanup?.();},
 };
}
const draftKey='blink-profile-draft:member',quizKey='blink-customer-quiz-draft:member';
test('profile draft survives slow hydration; form is unavailable until authoritative read succeeds',async()=>{
 const storage=new Map([[draftKey,{name:'unsaved',email:'',allergens:[]}]]),r=rig('profile',storage),read=defer();r.ops.profile=()=>read.promise;
 r.render();await r.flush();assert.match(r.text(),/正在讀取基本資料/);assert.equal(storage.get(draftKey).name,'unsaved');
 read.resolve({name:'server',email:'',allergens:[]});await r.flush();assert.match(r.text(),/恢復上次未儲存/);r.input('unsaved','edited');assert.equal(storage.get(draftKey).name,'edited');
});
test('failed profile read preserves draft, blocks saving and allows one explicit fresh retry',async()=>{
 const r=rig('profile',new Map([[draftKey,{name:'draft',email:'',allergens:[]}]]));r.ops.profile=async()=>{throw Error('offline');};r.render();await r.flush();
 assert.match(r.text(),/草稿已保留/);assert.equal(r.calls.filter(c=>c.name==='save').length,0);assert.equal(r.storage.get(draftKey).name,'draft');
 r.ops.profile=async()=>({name:'server',email:'',allergens:[]});r.click('重新讀取基本資料',true);await r.flush();assert.match(r.text(),/恢復上次未儲存/);assert.equal(r.calls.filter(c=>c.name==='profile').length,2);assert.equal(r.calls.filter(c=>c.name==='profile')[1].args[1].force,true);
});
test('profile save coalesces same-tick clicks and preserves edits made while awaiting acknowledgement',async()=>{
 const r=rig('profile'),saved=defer();r.ops.save=()=>saved.promise;r.render();await r.flush();r.input('server','sent');r.click('儲存',true);await r.flush();r.input('sent','newer');
 saved.resolve({name:'canonical',email:'',allergens:[]});await r.flush();assert.equal(r.calls.filter(c=>c.name==='save').length,1);assert.equal(r.storage.get(draftKey).name,'newer');assert.equal(r.storage.get('blink-profile:member').name,'canonical');assert.match(r.text(),/後續修改尚未儲存/);
});
test('confirmed canonical profile survives reopen without an obsolete draft',async()=>{
 const r=rig('profile');r.ops.save=async p=>({...p,name:'normalized'});r.render();await r.flush();r.input('server','entered');r.click('儲存');await r.flush();assert.equal(r.storage.has(draftKey),false);assert.match(r.text(),/資料已儲存完成/);
 const reopen=rig('profile',r.storage);reopen.ops.profile=async()=>({name:'normalized',email:'',allergens:[]});reopen.render();await reopen.flush();reopen.input('normalized','next');
});
test('unmounted profile identity cannot start data reads or write cached identity',async()=>{
 const r=rig('profile'),id=defer();r.ops.account=()=>id.promise;r.render();r.unmount();id.resolve({user_id:'old'});await r.flush();assert.equal(r.calls.length,1);assert.equal(r.storage.size,0);
});
test('quiz selection before Next survives reload and rejects stale option IDs',async()=>{
 const r=rig('quiz');r.render();await r.flush();r.click('選項 B');await r.flush();assert.equal(r.storage.get(quizKey).selectedOptionId,'b');
 const reopened=rig('quiz',r.storage);reopened.render();await reopened.flush();assert.match(reopened.button('選項 B').props.className,/selected/);assert.equal(reopened.calls.filter(c=>c.name==='latest').length,0);
});
test('malformed old quiz draft is sanitized and cannot crash restore',async()=>{
 const r=rig('quiz',new Map([[quizKey,{currentIndex:'bad',selectedOptionId:'obsolete',finished:true}]]));r.render();await r.flush();assert.match(r.text(),/第一題/);assert.doesNotMatch(r.button('選項 A').props.className,/selected/);
});
test('completed member quiz reopens from existing latest endpoint without submitting again',async()=>{
 const r=rig('quiz');r.ops.latest=async()=>({ok:true,has_completed:true,result:completed});r.render();await r.flush();assert.match(r.text(),/價格敏感型/);assert.match(r.text(),/已儲存/);assert.equal(r.calls.filter(c=>c.name==='submit').length,0);
});
test('retake consumes reset once; empty and partial attempts survive reopening instead of old result',async()=>{
 let consumed=0;const r=rig('quiz',new Map([[quizKey,{currentIndex:1,answers:{q1:'a'},selectedOptionId:'c'}]]),{resetDraft:true,onResetConsumed:()=>consumed++});r.render();await r.flush();assert.equal(consumed,1);assert.match(r.text(),/第一題/);assert.equal(r.calls.filter(c=>c.name==='latest').length,0);
 const fresh=rig('quiz',r.storage);fresh.render();await fresh.flush();assert.match(fresh.text(),/第一題/);assert.equal(fresh.calls.filter(c=>c.name==='latest').length,0);assert.equal(r.storage.has(quizKey),true);fresh.click('選項 A');await fresh.flush();
 const reopened=rig('quiz',r.storage);reopened.render();await reopened.flush();assert.match(reopened.button('選項 A').props.className,/selected/);
});
test('quiz submit single-flight and failed response preserve completed answers for manual recovery',async()=>{
 const r=rig('quiz',new Map([[quizKey,{currentIndex:1,answers:{q1:'a',q2:'c'},selectedOptionId:'c',finished:true}]])),saved=defer();r.ops.submit=()=>saved.promise;r.render();await r.flush();r.click('查看我的消費人格',true);await r.flush();assert.equal(r.calls.filter(c=>c.name==='submit').length,1);assert.equal(r.button('重新作答').props.disabled,true);
 saved.reject(Error('offline'));await r.flush();assert.equal(r.storage.get(quizKey).answers.q1,'a');assert.match(r.text(),/測驗送出失敗/);
});
test('guest completed result stays session-only and restores without member reads',async()=>{
 const key='blink-customer-quiz-draft:guest-fixture';const r=rig('quiz',new Map([[key,{currentIndex:1,answers:{q1:'a',q2:'c'},selectedOptionId:'c',finished:true}]]));r.ops.identity=async()=>'guest-fixture';r.ops.submit=async()=>({...completed,quiz_result_id:null,persisted:false});r.render();await r.flush();r.click('查看我的消費人格');await r.flush();assert.equal(r.storage.has(key),false);
 const reopened=rig('quiz',r.storage);reopened.ops.identity=async()=>'guest-fixture';reopened.render();await reopened.flush();assert.match(reopened.text(),/尚未寫入會員資料/);assert.equal(reopened.calls.filter(c=>c.name==='latest').length,0);
});
test('late quiz identity after unmount never starts question or result requests',async()=>{
 const r=rig('quiz'),id=defer();r.ops.identity=()=>id.promise;r.render();r.unmount();id.resolve('old');await r.flush();assert.equal(r.calls.length,1);
});
function apiRig(file) {
 const invalidated=[],calls=[];let payload={};
 const context={exports:{},URLSearchParams,AbortSignal,process:{env:{}},fetch:async(...args)=>{calls.push(args);return{ok:true,json:async()=>payload};},require:name=>{
  if(name==='@/lib/api-origin')return {API_ORIGIN:''};
  if(name==='@/lib/query-cache')return {invalidateQuery:key=>invalidated.push(key),queryCached:(_key,fn)=>fn()};
  if(name==='@/lib/fetch-with-body-deadline')return {fetchWithBodyDeadline:context.fetch};
  assert.fail(name);
 }};vm.runInNewContext(code(file),context,{timeout:1000});return{api:context.exports,invalidated,calls,set:p=>{payload=p;}};
}
test('profile API rejects false or missing acknowledgements and malformed reads, returns canonical success',async()=>{
 const r=apiRig('../lib/api.ts');r.set({ok:false});await assert.rejects(r.api.saveProfile({name:'test'},'member'));await assert.rejects(r.api.getProfile('member'));
 r.set({ok:true,profile:{name:'canonical'}});assert.equal((await r.api.saveProfile({name:'test'},'member')).name,'canonical');assert.equal((await r.api.getProfile('member',{force:true})).name,'canonical');assert.ok(r.invalidated.every(key=>key==='profile:member'));
});
test('quiz success invalidates only matching member caches; missing result proof is not reported saved',async()=>{
 const r=apiRig('../lib/quiz-api.ts');r.set(completed);await r.api.submitQuiz('member',{q1:'a'});assert.deepEqual(r.invalidated,['profile:member','quiz:latest:member']);
 r.set({ok:true});await assert.rejects(r.api.submitQuiz('member',{}));r.set({ok:true,has_completed:true,result:null});await assert.rejects(r.api.getLatestQuizResult('member'));
});

test('failed latest quiz read offers retry and never submits or wipes a stored member result',async()=>{
 const r=rig('quiz');r.ops.latest=async()=>{throw Error('offline');};r.render();await r.flush();assert.match(r.text(),/測驗暫時無法載入/);assert.equal(r.calls.filter(c=>c.name==='submit').length,0);
 r.ops.latest=async()=>({ok:true,has_completed:true,result:completed});r.click('重新載入題目');await r.flush();assert.match(r.text(),/價格敏感型/);assert.equal(r.calls.filter(c=>c.name==='latest').length,2);
});
test('profile remains editable when only latest quiz read fails; rejected promise is handled immediately',async()=>{
 const r=rig('profile'),read=defer();r.ops.profile=()=>read.promise;r.ops.latest=async()=>{throw Error('quiz offline');};r.render();await r.flush();read.resolve({name:'server',email:'',allergens:[]});await r.flush();r.input('server','edited');assert.equal(r.storage.get(draftKey).name,'edited');
});

test('submission recovery: lost acknowledgement keeps the same key across manual retry and reload',async()=>{
 const r=rig('quiz',new Map([[quizKey,{currentIndex:1,answers:{q1:'a',q2:'c'},selectedOptionId:'c',finished:true}]]));
 r.ops.submit=async()=>{throw Error('response lost');};r.render();await r.flush();r.click('查看我的消費人格');await r.flush();
 const key=r.calls.find(c=>c.name==='submit').args[4];assert.match(key,/^[0-9a-f-]{36}$/);assert.equal(r.storage.get(quizKey).submission.requestId,key);
 r.click('查看我的消費人格');await r.flush();assert.equal(r.calls.filter(c=>c.name==='submit')[1].args[4],key);
 const reopened=rig('quiz',r.storage);reopened.render();await reopened.flush();reopened.click('查看我的消費人格');await reopened.flush();
 assert.equal(reopened.calls.find(c=>c.name==='submit').args[4],key);assert.equal(reopened.storage.has(quizKey),false);
});
test('submission recovery: deliberate retake gets a new key even for identical answers',async()=>{
 const old=webcrypto.randomUUID(),r=rig('quiz',new Map([[quizKey,{currentIndex:1,answers:{q1:'a',q2:'c'},selectedOptionId:'c',finished:true,submission:{requestId:old,answers:JSON.stringify([['q1','a'],['q2','c']])}}]]));
 r.render();await r.flush();r.click('重新作答');await r.flush();r.click('選項 A');await r.flush();r.click('下一題');await r.flush();r.click('選項 C');await r.flush();r.click('完成測驗');await r.flush();r.click('查看我的消費人格');await r.flush();
 assert.notEqual(r.calls.find(c=>c.name==='submit').args[4],old);
});
test('submission recovery: storage failure prevents POST rather than losing retry key',async()=>{
 const r=rig('quiz',new Map([[quizKey,{currentIndex:1,answers:{q1:'a',q2:'c'},selectedOptionId:'c',finished:true}]]));r.render();await r.flush();
 r.storage.set=()=>{throw Error('storage full');};r.click('查看我的消費人格');await r.flush();assert.equal(r.calls.filter(c=>c.name==='submit').length,0);
});
test('submission recovery: guest does not receive a database submission key',async()=>{
 const r=rig('quiz',new Map([['blink-customer-quiz-draft:guest-fixture',{currentIndex:1,answers:{q1:'a',q2:'c'},selectedOptionId:'c',finished:true}]]));r.ops.identity=async()=>'guest-fixture';r.ops.submit=async()=>({...completed,persisted:false});r.render();await r.flush();r.click('查看我的消費人格');await r.flush();assert.equal(r.calls.find(c=>c.name==='submit').args[4],undefined);
});
test('submission recovery: API transmits the key and rejects mismatched confirmation without invalidating cache',async()=>{
 const r=apiRig('../lib/quiz-api.ts'),key=webcrypto.randomUUID();r.set({...completed,request_id:key});await r.api.submitQuiz('member',{q1:'a'},undefined,undefined,key);
 assert.equal(JSON.parse(r.calls[0][1].body).request_id,key);r.invalidated.length=0;r.set({...completed,request_id:webcrypto.randomUUID()});await assert.rejects(r.api.submitQuiz('member',{q1:'a'},undefined,undefined,key));assert.deepEqual(r.invalidated,[]);
});
test('submission recovery: a different member cannot restore another member submission key',async()=>{
 const old=webcrypto.randomUUID(),storage=new Map([[quizKey,{currentIndex:1,answers:{q1:'a',q2:'c'},finished:true,submission:{requestId:old,answers:'[]'}}]]),r=rig('quiz',storage);r.ops.identity=async()=>'other';r.render();await r.flush();assert.match(r.text(),/第一題/);assert.equal(r.calls.filter(c=>c.name==='submit').length,0);assert.equal(storage.get(quizKey).submission.requestId,old);
});

test('restored member result notifies the chat that the quiz is completed without resubmitting',async()=>{
 const states=[],r=rig('quiz',new Map(),{onCompletedChange:value=>states.push(value)});
 r.ops.latest=async()=>({ok:true,has_completed:true,result:completed});
 r.render();await r.flush();assert.match(r.text(),/價格敏感型/);
 assert.equal(states.at(-1),true);assert.equal(r.calls.filter(c=>c.name==='submit').length,0);
 r.click('重新作答');await r.flush();assert.equal(states.at(-1),false);assert.match(r.text(),/第一題/);
});

test('restored guest result also notifies completion without reading a member result',async()=>{
 const states=[],r=rig('quiz',new Map([['blink-customer-quiz-result:guest-fixture',{...completed,persisted:false}]]),{onCompletedChange:value=>states.push(value)});
 r.ops.identity=async()=>'guest-fixture';r.render();await r.flush();
 assert.match(r.text(),/尚未寫入會員資料/);assert.equal(states.at(-1),true);
 assert.equal(r.calls.filter(c=>['latest','submit'].includes(c.name)).length,0);
});

test('successful member submission renders its result and remains complete after reopening',async()=>{
 const states=[],r=rig('quiz',new Map([[quizKey,{currentIndex:1,answers:{q1:'a',q2:'c'},selectedOptionId:'c',finished:true}]]),{onCompletedChange:value=>states.push(value)});
 r.render();await r.flush();r.click('查看我的消費人格');await r.flush();
 assert.match(r.text(),/價格敏感型/);assert.match(r.text(),/已儲存/);assert.equal(states.at(-1),true);
 assert.equal(r.calls.filter(c=>c.name==='submit').length,1);assert.equal(r.storage.has(quizKey),false);
 const reopen=rig('quiz',r.storage,{onCompletedChange:value=>states.push(value)});
 reopen.ops.latest=async()=>({ok:true,has_completed:true,result:completed});reopen.render();await reopen.flush();
 assert.match(reopen.text(),/價格敏感型/);assert.equal(states.at(-1),true);assert.equal(reopen.calls.filter(c=>c.name==='submit').length,0);
});
