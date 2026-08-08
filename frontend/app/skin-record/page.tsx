"use client";

import { useEffect, useState } from "react";
import { FaceMap } from "@/components/FaceMap";
import { Icon } from "@/components/Icon";
import { PageHeader } from "@/components/PageHeader";
import { saveSkinRecord } from "@/lib/api";
import { readLocal, writeLocal } from "@/lib/storage";
import type { FaceRegion, SkinCondition, SkinRecordPayload } from "@/types";

const regionLabels: Record<FaceRegion, string> = { t_zone: "T 字部位", left_cheek: "左臉頰", right_cheek: "右臉頰", chin: "下巴" };
const conditionOptions: Array<{ value: SkinCondition; label: string }> = [
  { value: "dryness", label: "乾燥" }, { value: "oiliness", label: "出油" }, { value: "tightness", label: "緊繃" },
  { value: "redness_feeling", label: "泛紅感" }, { value: "roughness", label: "粗糙" }, { value: "sticky_feeling", label: "黏膩" }, { value: "stable", label: "穩定" }
];

export default function SkinRecordPage() {
  const [region, setRegion] = useState<FaceRegion>("t_zone");
  const [conditions, setConditions] = useState<SkinCondition[]>([]);
  const [severity, setSeverity] = useState(3);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const value = new URLSearchParams(window.location.search).get("message") ?? "";
    if (value) setNotes(value);
  }, []);

  function toggleCondition(value: SkinCondition) {
    setConditions((current) => current.includes(value) ? current.filter((item) => item !== value) : [...current, value]);
  }

  async function submit() {
    if (conditions.length === 0) {
      setNotice("請至少選擇一項肌膚狀態。");
      return;
    }
    const payload: SkinRecordPayload = {
      recordDate: new Date().toISOString().slice(0, 10), region, conditions, severity, notes
    };
    setSaving(true);
    try {
      await saveSkinRecord(payload);
      const old = readLocal<SkinRecordPayload[]>("blink-skin-records", []);
      writeLocal("blink-skin-records", [payload, ...old]);
      setNotice("今日膚況已記錄完成 ♡");
    } catch {
      setNotice("紀錄失敗，請稍後再試。");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="content-wrap record-page">
      <PageHeader eyebrow="TODAY'S SKIN" title="膚況紀錄" description="依序選擇部位、狀態與程度，完成今天的正式紀錄。"/>

      <section className="record-layout">
        <div className="retro-frame face-select-panel">
          <span className="section-tab">STEP 1 選擇部位</span>
          <FaceMap selected={region} onSelect={setRegion}/>
          <div className="region-switches">{(Object.keys(regionLabels) as FaceRegion[]).map((item) => <button key={item} className={region === item ? "active" : ""} onClick={() => setRegion(item)}>{regionLabels[item]}</button>)}</div>
        </div>

        <div className="retro-frame record-form-panel">
          <span className="section-tab lavender">STEP 2 填寫狀態</span>
          <div className="selected-region"><span>目前部位</span><strong>{regionLabels[region]}</strong></div>
          <div className="record-field"><label>今天的肌膚狀態</label><div className="condition-grid">{conditionOptions.map((item) => <button key={item.value} className={conditions.includes(item.value) ? "active" : ""} onClick={() => toggleCondition(item.value)}>{item.label}</button>)}</div></div>
          <div className="record-field"><label>感受程度</label><div className="severity-row">{[1,2,3,4,5].map((level) => <button key={level} className={severity === level ? "active" : ""} onClick={() => setSeverity(level)}><span>{level}</span><small>{["輕微","稍微","明顯","嚴重","非常嚴重"][level-1]}</small></button>)}</div></div>
          <div className="record-field"><label htmlFor="notes">補充說明</label><textarea id="notes" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="例如：持續兩天、洗臉後更明顯、今天有更換保養品……"/></div>
          {notice ? <p className="inline-notice">{notice}</p> : null}
          <button className="glossy-primary full-button" onClick={submit} disabled={saving}>{saving ? "儲存中…" : <><Icon name="check"/>完成今日紀錄</>}</button>
        </div>
      </section>
    </div>
  );
}
