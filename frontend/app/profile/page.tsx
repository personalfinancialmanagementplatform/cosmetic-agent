"use client";

import { useEffect, useMemo, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { Icon } from "@/components/Icon";
import { saveProfile } from "@/lib/api";
import {
  bindUnsavedChangesGuard,
  readLocal,
  readSession,
  removeSession,
  writeLocal,
  writeSession,
} from "@/lib/storage";
import type { ProfileForm } from "@/types";

const skinTypes = ["油性肌", "乾性肌", "中性肌", "混合肌"];
const allergenOptions = ["酒精", "香料", "水楊酸", "果酸"];
const PROFILE_DRAFT_KEY = "blink-profile-draft";

const initialProfile: ProfileForm = {
  name: "王小美",
  gender: "女",
  birthday: "2004-10-20",
  email: "abcd@gmail.com",
  lineBound: true,
  skinType: "油性肌",
  allergens: ["酒精", "水楊酸"],
  otherAllergen: "",
  customerType: "猶豫型人格"
};

export default function ProfilePage() {
  const [profile, setProfile] = useState(initialProfile);
  const [savedProfile, setSavedProfile] = useState(initialProfile);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    const saved = readLocal("blink-profile", initialProfile);
    const draft = readSession<ProfileForm | null>(PROFILE_DRAFT_KEY, null);
    setSavedProfile(saved);
    setProfile(draft ?? saved);
    if (draft) setNotice("已恢復上次未儲存的草稿。");
  }, []);

  const isDirty = useMemo(
    () => JSON.stringify(profile) !== JSON.stringify(savedProfile),
    [profile, savedProfile],
  );

  useEffect(() => {
    if (isDirty) writeSession(PROFILE_DRAFT_KEY, profile);
    else removeSession(PROFILE_DRAFT_KEY);
  }, [isDirty, profile]);

  useEffect(() => {
    if (!isDirty) return;
    return bindUnsavedChangesGuard("基本資料尚未儲存，確定要離開嗎？");
  }, [isDirty]);

  function update<K extends keyof ProfileForm>(key: K, value: ProfileForm[K]) {
    setProfile((current) => ({ ...current, [key]: value }));
  }

  function toggleAllergen(value: string) {
    update(
      "allergens",
      profile.allergens.includes(value)
        ? profile.allergens.filter((item) => item !== value)
        : [...profile.allergens, value]
    );
  }

  async function handleSave() {
    setSaving(true);
    setNotice("");
    try {
      await saveProfile(profile);
      writeLocal("blink-profile", profile);
      setSavedProfile(profile);
      removeSession(PROFILE_DRAFT_KEY);
      setNotice("資料已儲存完成 ♡");
    } catch {
      setNotice("儲存失敗，請稍後再試。");
    } finally {
      setSaving(false);
    }
  }

  function handleCancel() {
    setProfile(savedProfile);
    removeSession(PROFILE_DRAFT_KEY);
    setNotice("");
  }

  return (
    <div className="content-wrap profile-page">
      <PageHeader eyebrow="MY PROFILE" title="基本資料" description="保留原本的資料結構，改成少女手帳式的分區表單。"/>

      <section className="retro-frame profile-section">
        <span className="section-tab">基本資訊</span>
        <div className="form-grid">
          <label><span>姓名</span><input value={profile.name} onChange={(e) => update("name", e.target.value)}/></label>
          <label><span>性別</span><select value={profile.gender} onChange={(e) => update("gender", e.target.value)}><option>女</option><option>男</option><option>其他</option><option>不透露</option></select></label>
          <label><span>生日</span><input type="date" value={profile.birthday} onChange={(e) => update("birthday", e.target.value)}/></label>
          <label><span>Email</span><input type="email" value={profile.email} onChange={(e) => update("email", e.target.value)}/></label>
          <div className="form-row"><span>LINE 綁定</span><div className={`binding-status ${profile.lineBound ? "bound" : ""}`}><Icon name={profile.lineBound ? "check" : "lock"}/>{profile.lineBound ? "已綁定" : "尚未綁定"}<button onClick={() => update("lineBound", !profile.lineBound)}>{profile.lineBound ? "解除" : "綁定"}</button></div></div>
        </div>
      </section>

      <section className="retro-frame profile-section">
        <span className="section-tab lavender">肌膚資訊</span>
        <div className="choice-row">
          <strong>目前膚質</strong>
          <div className="choice-list">{skinTypes.map((item) => <button key={item} className={profile.skinType === item ? "selected" : ""} onClick={() => update("skinType", item)}>{item}</button>)}</div>
        </div>
        <div className="choice-row align-start">
          <strong>過敏原</strong>
          <div className="allergen-area">
            <div className="choice-list">{allergenOptions.map((item) => <button key={item} className={profile.allergens.includes(item) ? "selected" : ""} onClick={() => toggleAllergen(item)}>{item}</button>)}</div>
            <input value={profile.otherAllergen} onChange={(e) => update("otherAllergen", e.target.value)} placeholder="其他過敏原"/>
          </div>
        </div>
      </section>

      <section className="retro-frame personality-card">
        <span className="personality-star">★</span>
        <div><small>你的消費人格</small><h2>{profile.customerType}</h2><p>你會先蒐集資訊、比較差異，再做出購買決定。</p></div>
        <button className="outline-button"><Icon name="refresh"/>重新測驗</button>
      </section>

      <div className="page-actions">
        {notice ? <span className="save-notice">{notice}</span> : null}
        <button className="ghost-button" onClick={handleCancel}>取消</button>
        <button className="glossy-primary" onClick={handleSave} disabled={saving}>{saving ? "儲存中…" : "儲存變更"}</button>
      </div>
    </div>
  );
}
