import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import test from 'node:test';
const require = createRequire(import.meta.url), ts=require('typescript');
const compile = path => ts.transpileModule(readFileSync(new URL(path, import.meta.url),'utf8'),{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX}}).outputText;
const pageCode=compile('../app/login/page.tsx'), apiCode=compile('../lib/account-api.ts');
function rig(hostname = "localhost") {
  let cursor=0; const states=[], calls=[], navigation=[], events=[], popups=[], ticks=[]; let outcome=()=>({ok:true,status:202,json:async()=>({ok:true,request_id:'fixture-id',expires_in_seconds:600})});
  const fetchMock=async(url,init,options)=>{ calls.push({url,init,options}); return await outcome(); };
  const api={exports:{},Error,require:name=>{
    if(name==='@/lib/api-origin') return {API_ORIGIN:'',browserMemberAuthBase:()=>'/member-auth',browserMemberAuthUrl:path=>'/member-auth'+path};
    if(name==='@/lib/fetch-with-body-deadline') return {fetchWithBodyDeadline:fetchMock};
    throw Error('Unexpected import '+name);
  }};vm.runInNewContext(apiCode,api);
  const hooks={useEffect:()=>{},useState:initial=>{const i=cursor++;if(!(i in states))states[i]=initial;return [states[i],value=>{states[i]=value;}];},useRef:initial=>{const i=cursor++;if(!(i in states))states[i]={current:initial};return states[i];}};
  const context={exports:{},Error,URLSearchParams,Event,fetch:fetchMock,sessionStorage:{setItem(){}},window:{location:{hostname,search:'?next=%2Fprofile',assign:url=>navigation.push(url)},open:(...args)=>{popups.push(args);return {closed:false,close(){}};},setInterval:callback=>{ticks.push(callback);return ticks.length;},clearInterval:()=>{},dispatchEvent:event=>events.push(event.type)},require:name=>{
    if(name==='react')return hooks;
    if(name==='react/jsx-runtime')return {jsx:(type,props)=>({type,props}),jsxs:(type,props)=>({type,props}),Fragment:'fragment'};
    if(name==='next/link')return {default:'a'};
    if(name==='next/navigation')return {useRouter:()=>({replace:path=>navigation.push(path),refresh:()=>navigation.push('refresh')})};
    if(name==='@/lib/account-api')return api.exports;
    if(name==='@/lib/api-origin')return {browserMemberAuthUrl:path=>'/member-auth'+path,isLoopbackHostname:host=>host==='localhost'};
    if(name==='@/lib/auth-client')return {getCurrentAuthIdentity:async()=>({userId:'fixture-user'})};
    if(name==='@/lib/safe-next-path')return {safeNextPath:path=>path};
    throw Error('Unexpected import '+name);
  }};vm.runInNewContext(pageCode,context);
  let tree;
  const all=node=>!node||typeof node!=='object'?[]:[node,...[node.props?.children].flat(Infinity).flatMap(all)];
  const text=node=>typeof node==='string'?node:node&&typeof node==='object'?[node.props?.children].flat(Infinity).map(text).join(''):'';
  const render=()=>{cursor=0;tree=context.exports.default();};
  const button=label=>all(tree).find(n=>n.type==='button' && text(n)===label);
  const field=label=>{const n=all(tree).find(n=>n.type==='label'&&text(n).trim()===label);assert.ok(n,'Missing input '+label);return all(n).find(n=>n.type==='input');};
  const fill=(label,value)=>{field(label).props.onChange({target:{value}});render();};
  const click=label=>{const b=button(label);assert.ok(b,label);b.props.onClick();render();};
  const submit=()=>{const result=all(tree).find(n=>n.type==='form').props.onSubmit({preventDefault(){}});render();return result.finally(render);};
  const register=()=>{click('註冊');fill('Email','Member@example.test');fill('會員帳號','member123');fill('會員密碼','MemberPass123');fill('再次輸入密碼','MemberPass123');};
  render();return {calls,navigation,events,popups,ticks,fill,click,submit,register,field,button,render,setOutcome:value=>{outcome=value;},text:()=>text(tree)};
}
test('registration requests a code then confirms using existing member proxy and one client',async()=>{
 const r=rig();r.register();await r.submit();assert.equal(r.calls.length,1);
 assert.equal(r.calls[0].url,'/member-auth/password/register/request');assert.deepEqual(JSON.parse(r.calls[0].init.body),{email:'member@example.test'});
 assert.equal(r.calls[0].init.credentials,'include');assert.equal(r.calls[0].options.timeoutMs,15000);
 assert.equal(r.navigation.length,0);assert.equal(r.field('Email').props.disabled,true);
 r.fill('Email 驗證碼','123456');r.setOutcome(()=>({ok:true,json:async()=>({ok:true})}));await r.submit();
 assert.equal(r.calls[1].url,'/member-auth/password/register/confirm');assert.deepEqual(JSON.parse(r.calls[1].init.body),{request_id:'fixture-id',code:'123456',username:'member123',password:'MemberPass123'});
 assert.deepEqual(r.events,['blink-auth-updated']);assert.deepEqual(r.navigation,['/profile','refresh']);
});
test('rapid duplicate submit cannot send duplicate mail and mode remains locked',async()=>{
 const r=rig();r.register();let finish;r.setOutcome(()=>new Promise(resolve=>{finish=resolve;}));const first=r.submit();await r.submit();r.click('登入');assert.equal(r.calls.length,1);
 finish({ok:true,json:async()=>({request_id:'fixture-id',expires_in_seconds:600})});await first;assert.ok(r.button('驗證並建立會員帳號'));assert.equal(r.calls.length,1);
});
test('bad code preserves request for correction; no automatic resend',async()=>{
 const r=rig();r.register();await r.submit();r.fill('Email 驗證碼','999999');r.setOutcome(()=>({ok:false,status:400,json:async()=>({detail:'驗證碼不正確'})}));await r.submit();
 assert.match(r.text(),/驗證碼不正確/);assert.equal(r.calls.length,2);assert.equal(r.navigation.length,0);assert.equal(r.field('Email').props.disabled,true);
});
test('changing email discards old challenge and requires explicit new request',async()=>{
 const r=rig();r.register();await r.submit();r.fill('Email 驗證碼','123456');r.click('修改 Email 或重新取得驗證碼');assert.equal(r.calls.length,1);assert.equal(r.field('Email').props.disabled,false);assert.ok(r.button('寄送 Email 驗證碼'));
 r.fill('Email','other@example.test');await r.submit();assert.equal(r.calls[1].url,'/member-auth/password/register/request');assert.equal(JSON.parse(r.calls[1].init.body).email,'other@example.test');assert.equal(r.field('Email 驗證碼').props.value,'');
});
test('timeout is reported once without resend or successful navigation',async()=>{
 const r=rig();r.register();r.setOutcome(()=>{throw Error('Request timed out');});await r.submit();assert.equal(r.calls.length,1);assert.equal(r.navigation.length,0);assert.ok(r.button('寄送 Email 驗證碼'));
});
test('existing password login still uses login route and session notification',async()=>{
 const r=rig();r.fill('會員帳號','member123');r.fill('會員密碼','MemberPass123');await r.submit();assert.equal(r.calls[0].url,'/member-auth/password/login');assert.deepEqual(r.events,['blink-auth-updated']);
});

test('main local OAuth popup still confirms identity and routes to provider success',async()=>{
 const r=rig();r.click('Google');assert.equal(r.popups.length,1);
 assert.equal(r.popups[0][0],'/member-auth/google/login?next=%2Fprofile');
 assert.equal(r.navigation.length,0);await r.ticks[0]();
 assert.deepEqual(r.navigation,['/login/google-success']);assert.equal(r.calls.length,0);
});
test('main deployed OAuth redirects directly without opening a local popup',()=>{
 const r=rig('app.example.test');r.click('LINE');assert.equal(r.popups.length,0);
 assert.deepEqual(r.navigation,['/member-auth/line/login?next=%2Fprofile']);
});
