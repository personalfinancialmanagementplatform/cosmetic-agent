import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import vm from "node:vm";
import test from "node:test";
const require = createRequire(import.meta.url), ts = require("typescript");
const modules = new Map();
function load(path) {
  if (modules.has(path)) return modules.get(path);
  const context = { exports: {}, URL, Date, fetch() { assert.fail("Network forbidden"); }, require(name) {
    if (name === "react") return { useMemo: fn => fn() };
    if (name === "react/jsx-runtime") return { jsx: (type, props) => ({ type, props }), jsxs: (type, props) => ({ type, props }) };
    if (name === "date-fns") return require(name);
    if (name === "next/link") return { default: "a" };
    if (name.endsWith(".module.css")) return { default: new Proxy({}, { get: (_, key) => key }) };
    const paths = { "@/lib/skin-severity": "../lib/skin-severity.ts", "@/lib/skin-report-period": "../lib/skin-report-period.ts", "./skin-wellness": "../lib/skin-wellness.ts", "@/lib/skin-wellness": "../lib/skin-wellness.ts",
      "@/lib/skin-report-scoring": "../lib/skin-report-scoring.ts", "./CompactSkinReport": "../components/CompactSkinReport.tsx", "./SkinReportAnalysis": "../components/SkinReportAnalysis.tsx", "./compact-report-metrics": "../components/compact-report-metrics.ts" };
    assert.ok(paths[name], "Unexpected import " + name); return load(paths[name]);
  }};
  vm.runInNewContext(ts.transpileModule(readFileSync(new URL(path, import.meta.url), "utf8"), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText, context, { timeout: 1000 });
  modules.set(path, context.exports); return context.exports;
}
const { buildReportScores: score } = load("../lib/skin-report-scoring.ts");
const row = (date, severity = 2, extra = {}) => ({ record_id: date, date, issue: "dryness", severity,
  zone: "left_cheek", record_status: "recorded", stability_source: null, products: [], ...extra });
const zone = report => report.zones.find(z => z.zone === "left_cheek");
const week = ["2026-12-01", "2026-12-02", "2026-12-03"];
test("3 days at levels 1, 2, 3 yield burden 40 and 3/28 coverage, not health 60", () => {
  const r = score(week.map((d, i) => row(d, i + 1)), "2026-12-06");
  assert.equal(zone(r).score, 40); assert.equal(r.coverage, 10.7); assert.equal(r.cells, 3);
});
test("duplicates do not inflate coverage; same-day issues use max of issue means", () => {
  const rows = week.map(d => row(d, 2)); rows.push(rows[0]);
  rows.push(row(week[0], 4, { record_id: "higher" }));
  rows.push(row(week[0], 5, { record_id: "other-issue", issue: "acne" }));
  const z = zone(score(rows, "2026-12-06")); assert.equal(z.days, 3); assert.equal(z.score, 60);
});
test("unknown and unconfirmed stable never become zero; invalid ratings leave gaps", () => {
  for (const severity of [null, NaN, Infinity, 0, 6, true, "2"]) {
    const z = zone(score(week.map(d => row(d, severity)), "2026-12-06"));
    assert.equal(z.score, null); assert.equal(z.days, 0);
  }
  assert.equal(zone(score(week.map(d => row(d, null, { record_status: "stable" })), "2026-12-06")).score, null);
  assert.equal(zone(score(week.map(d => row(d, null, { record_status: "stable", stability_source: "user_reported" })), "2026-12-06")).score, 0);
});
test("an ungraded symptom overrides a same-day stable claim; fewer than 3 days has no score", () => {
  const rows = week.map(d => row(d, null, { record_status: "stable", stability_source: "agent_confirmed" }));
  rows.push(row(week[0], null, { record_id: "ungraded" }));
  const z = zone(score(rows, "2026-12-06")); assert.equal(z.days, 2); assert.equal(z.score, null);
});
test("trend compares same issue and zone across disjoint 7-day windows", () => {
  const rows = week.map(d => row(d, 2));
  rows.push(...["2026-11-24", "2026-11-25", "2026-11-26"].map(d => row(d, 4)));
  rows.push(row("2026-12-07", 5), row("2026-11-22", 5), row("2026-12-02", 5, { record_id: "other-zone", zone: "chin" }));
  const t = zone(score(rows, "2026-12-06")).trends[0];
  assert.equal(t.current.length, 3); assert.equal(t.previous.length, 3); assert.equal(t.delta, -40);
});
test("one-off issues, stable days and other free-text issues do not fabricate trends", () => {
  const rows = week.map(d => row(d, 2));
  rows.push(...["2026-11-24", "2026-11-25", "2026-11-26"].map(d => row(d, null, { record_status: "stable", stability_source: "user_reported" })));
  assert.equal(zone(score(rows, "2026-12-06")).trends[0].delta, null);
  assert.equal(zone(score(week.map(d => row(d, 2, { issue: "other" })), "2026-12-06")).trends.length, 0);
});
test("conflicting IDs and malformed dates are excluded; original records stay untouched", () => {
  const rows = week.map(d => row(d, 2)); const before = JSON.stringify(rows);
  const r = score([...rows, row(week[0], 5), row("2026-02-30", 3)], "2026-12-06");
  assert.equal(r.conflicts, 1); assert.equal(zone(r).days, 2); assert.equal(JSON.stringify(rows), before);
  assert.throws(() => score([], "2026-02-30"));
});
const nodes = n => !n || typeof n !== "object" ? [] : [n, ...[n.props?.children].flat(Infinity).flatMap(nodes)];
const text = n => typeof n === "string" || typeof n === "number" ? String(n) : n && typeof n === "object" ? [n.props?.children].flat(Infinity).map(text).join("") : "";
function expand(node) {
 if (!node || typeof node !== "object") return node;
 if (Array.isArray(node)) return node.map(expand);
 if (typeof node.type === "function") return expand(node.type(node.props));
 return {...node,props:{...node.props,children:expand(node.props?.children)}};
}
test("original radar and single-concern trend are restored with analysis only below record panels", () => {
 const { ScoredSkinReport } = load("../components/ScoredSkinReport.tsx");
 const records = week.flatMap(d => [row(d,2,{note:"[DEMO 虛構資料]"}),row(d,4,{record_id:"acne"+d,zone:"chin",issue:"acne"})]);
 const tree=expand(ScoredSkinReport({records,range:{from:new Date("2026-11-30T12:00:00"),to:new Date("2026-12-06T12:00:00")},onRangeChange(){},recommendations:null,recommendationsLoading:false}));
 const all=nodes(tree),charts=all.filter(n=>n.type==="svg");
 assert.equal(charts.length,2);
 assert.match(charts[0].props["aria-label"],/六向紀錄表現/);
 assert.match(charts[1].props["aria-label"],/每日分級與三日移動平均/);
 const trendLabel=charts[1].props["aria-label"];
 assert.ok(!(trendLabel.includes("痘痘")&&trendLabel.includes("乾燥")),"trend must represent a single concern");
 assert.ok(all.some(n=>n.props?.["aria-label"]==="四個部位紀錄"));
 assert.ok(all.some(n=>n.props?.["aria-label"]==="圖表下方分析摘要"));
 assert.ok(all.findIndex(n=>n.props?.["aria-label"]==="四個部位紀錄") < all.findIndex(n=>n.props?.["aria-label"]==="圖表下方分析摘要"));
 assert.equal(all.filter(n=>n.type==="details").length,1);
 assert.ok(all.filter(n=>n.type==="details").every(n=>!n.props.open));
 assert.match(text(tree),/01觀察重點/);
 assert.match(text(tree),/02變化比較/);
 assert.match(text(tree),/03保養建議/);
 assert.doesNotMatch(text(tree),/期間分析重點/);
 assert.doesNotMatch(text(tree),/四個部位的七日困擾指數折線圖/);
});
test("report excludes removed product recommendations", () => {
 const { ScoredSkinReport } = load("../components/ScoredSkinReport.tsx");
 const tree=expand(ScoredSkinReport({records:week.map(d=>row(d)),range:{from:new Date("2026-11-30T12:00:00"),to:new Date("2026-12-06T12:00:00")},onRangeChange(){},
  recommendations:{products:[{id:"p",name:"不應顯示的商品"}],basis:"",excluded_ingredients:[]},recommendationsLoading:false}));
 assert.doesNotMatch(text(tree),/不應顯示的商品|商品推薦|商品候選/);
});

test("removed AI interpretation stays hidden while severity and personalized care remain",()=>{
 const { SkinReportAnalysis }=load("../components/SkinReportAnalysis.tsx");
 const tree=expand(SkinReportAnalysis({records:week.map(d=>row(d)),range:{from:new Date("2026-11-30T12:00:00"),to:new Date("2026-12-06T12:00:00")},recommendations:null,recommendationsLoading:false,
  analysis:{status:"ai",summary:{headline:"焦點在左頰",detail:"三天都有乾燥紀錄"},observations:[],actions:[{steps:["追蹤產品使用感受"]}],follow_up:{items:["固定時間記錄"]},care_advice:{rows:[{label:"左頰 · 乾燥",action:"保留個人保養內容",basis:"依有效紀錄與個人設定"}],note:"成分需核對排除條件",sources:[]}}}));
 const words=text(tree);assert.doesNotMatch(words,/焦點在左頰|三天都有乾燥紀錄|追蹤產品使用感受/);
 assert.match(words,/保留個人保養內容/);assert.match(words,/依有效紀錄與個人設定/);
 assert.match(words,/1 輕微/);assert.match(words,/5 嚴重/);assert.match(words,/局部乾燥或輕微粗糙/);
 assert.equal(nodes(tree).filter(n=>n.type==="details").length,1);
 assert.ok(nodes(tree).filter(n=>n.type==="details").every(n=>!n.props.open));
 assert.ok(!nodes(tree).some(n=>["下一步追蹤","商品候選"].includes(n.props?.["aria-label"])));assert.doesNotMatch(words,/補充 AI 解讀/);
});


test("14 and 30 day reports include the full range and compare equally long preceding periods",()=>{
 for(const days of [14,30]){
  const result=score([row("2026-12-06"),row("2026-11-24")],"2026-12-06",days);
  assert.equal(result.dates.length,days);assert.equal(result.priorDates.length,days);assert.equal(result.expectedCells,days*4);
  assert.equal(result.dates.at(-1),"2026-12-06");assert.ok(result.priorDates.at(-1)<result.dates[0]);
  const wellness=load("../lib/skin-wellness.ts").buildWellness([row("2026-12-06"),row("2026-11-24")],result.dates[0],"2026-12-06");
  assert.equal(wellness.focus.values.length,days);assert.equal(wellness.focus.values.at(-1).value,2);
 }
});
