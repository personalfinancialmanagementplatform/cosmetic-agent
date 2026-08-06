"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { BlinkGirlSticker } from "@/components/Illustrations";
import { Icon } from "@/components/Icon";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    router.push("/");
  }

  return (
    <main className="login-page">
      <section className="login-window">
        <div className="login-deco" aria-hidden="true">✦ ♡ ✦</div>
        <div className="login-brand">
          <span>BLINK AI</span>
          <strong>MY BEAUTY COMPANION</strong>
          <p>用輕鬆可愛的方式，開始你的個人化藥妝旅程。</p>
          <BlinkGirlSticker/>
        </div>
        <form className="login-form" onSubmit={submit}>
          <span className="eyebrow-badge">WELCOME BACK</span>
          <h1>登入 BLINK AI</h1>
          <label>電子信箱<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@example.com" required/></label>
          <label>密碼<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="請輸入密碼" required/></label>
          <button className="glossy-primary" type="submit">登入</button>
          <div className="login-divider"><span>或使用快速登入</span></div>
          <button className="social-login line-login" type="button" onClick={() => router.push("/")}>LINE 登入</button>
          <button className="social-login" type="button" onClick={() => router.push("/")}>Google 登入</button>
          <p className="register-link">還沒有帳號？<button type="button">立即註冊</button></p>
          <div className="privacy-note"><Icon name="lock"/> 登入後才會載入你的個人膚況與紀錄。</div>
        </form>
      </section>
    </main>
  );
}
