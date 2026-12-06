"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { browserMemberAuthUrl, isLoopbackHostname } from "@/lib/api-origin";
import { getCurrentAuthIdentity } from "@/lib/auth-client";
import { safeNextPath as normalizeNextPath } from "@/lib/safe-next-path";

const POST_LOGIN_REDIRECT_KEY = "blink_post_login_redirect";

type Mode = "login" | "register";
type Provider = "google" | "line";
type RegisterStep = "details" | "verification";

function safeNextPath(): string {
  if (typeof window === "undefined") return "/";
  const candidate = new URLSearchParams(window.location.search).get("next") || "/";
  return normalizeNextPath(candidate);
}

async function readError(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: unknown };
    if (response.status === 401) return "帳號或密碼不正確";
    if (response.status === 409) return "這個帳號已有人使用";
    if (response.status === 429) return "嘗試次數過多，請稍後再試";
    if (typeof payload.detail === "string" && payload.detail.trim()) {
      return payload.detail;
    }
  } catch {
    // Use the stable fallback below when the API is temporarily unavailable.
  }
  return "登入服務暫時無法使用，請稍後再試";
}

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [registrationRequestId, setRegistrationRequestId] = useState("");
  const [registerStep, setRegisterStep] = useState<RegisterStep>("details");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  function changeMode(nextMode: Mode) {
    setMode(nextMode);
    setPassword("");
    setConfirmPassword("");
    setVerificationCode("");
    setRegistrationRequestId("");
    setRegisterStep("details");
    setError("");
  }

  const stopProviderMonitor = useRef<(() => void) | null>(null);

  useEffect(() => () => stopProviderMonitor.current?.(), []);

  function startProviderLogin(provider: Provider) {
    const nextPath = safeNextPath();
    sessionStorage.setItem(POST_LOGIN_REDIRECT_KEY, nextPath);
    const loginPath = browserMemberAuthUrl(`/${provider}/login?next=${encodeURIComponent(nextPath)}`);
    if (!isLoopbackHostname(window.location.hostname)) {
      window.location.assign(loginPath);
      return;
    }

    stopProviderMonitor.current?.();
    setError("");
    const popup = window.open(loginPath, "blink-oauth-login", "popup,width=520,height=720");
    if (!popup) {
      setError("瀏覽器阻擋登入視窗，請允許彈出式視窗後再試一次");
      return;
    }
    const startedAt = Date.now();
    let active = true;
    let pending = false;
    const stop = () => {
      active = false;
      window.clearInterval(timer);
      if (stopProviderMonitor.current === stop) stopProviderMonitor.current = null;
    };
    const timer = window.setInterval(async () => {
      if (Date.now() - startedAt > 120_000) {
        stop();
        popup.close();
        setError("登入等待逾時，請再試一次");
        return;
      }
      if (pending) return;
      pending = true;
      try {
        if (await getCurrentAuthIdentity({ force: true }) && active) {
          stop();
          popup.close();
          router.replace(`/login/${provider}-success`);
          return;
        }
      } catch {
        // The member session can still be pending while the provider is open.
      } finally {
        pending = false;
      }
      if (active && popup.closed) stop();
    }, 1_000);
    stopProviderMonitor.current = stop;
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    const normalizedUsername = username.trim();
    if (!normalizedUsername) {
      setError("請輸入會員帳號");
      return;
    }
    if (mode === "register" && !/^\S+@\S+\.\S+$/.test(email.trim())) {
      setError("請輸入正確的 Email");
      return;
    }
    if (password.length < 8) {
      setError("會員密碼至少需要 8 個字元");
      return;
    }
    if (mode === "register" && password !== confirmPassword) {
      setError("兩次輸入的密碼不一致");
      return;
    }
    if (
      mode === "register" &&
      registerStep === "verification" &&
      !verificationCode.trim()
    ) {
      setError("請輸入 Email 驗證碼");
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "register" && registerStep === "details") {
        const response = await fetch(
          browserMemberAuthUrl("/password/register/request"),
          {
            method: "POST",
            credentials: "include",
            cache: "no-store",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: email.trim().toLowerCase() }),
          },
        );
        if (!response.ok) throw new Error(await readError(response));
        const payload = (await response.json()) as {
          request_id?: unknown;
          challenge_id?: unknown;
        };
        const requestId =
          typeof payload.request_id === "string"
            ? payload.request_id
            : typeof payload.challenge_id === "string"
              ? payload.challenge_id
              : "";
        if (!requestId) throw new Error("無法建立 Email 驗證，請稍後再試");
        setRegistrationRequestId(requestId);
        setRegisterStep("verification");
        return;
      }

      const response = await fetch(
        mode === "register"
          ? browserMemberAuthUrl("/password/register/confirm")
          : browserMemberAuthUrl("/password/login"),
        {
          method: "POST",
          credentials: "include",
          cache: "no-store",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(
            mode === "register"
              ? {
                  request_id: registrationRequestId,
                  code: verificationCode.trim(),
                  username: normalizedUsername,
                  password,
                }
              : { username: normalizedUsername, password },
          ),
        },
      );
      if (!response.ok) throw new Error(await readError(response));

      window.dispatchEvent(new Event("blink-auth-updated"));
      router.replace(safeNextPath());
      router.refresh();
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "登入服務暫時無法使用，請稍後再試",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-page">
      <section className="login-window">
        <form className="login-form" onSubmit={submit} noValidate>
          <div className="login-heading">
            <span className="eyebrow-badge">WELCOME TO BLINK</span>
            <h1>
              {mode === "login" ? "登入" : "加入"} <em>BLINK AI</em>
            </h1>
            <p className="login-description">
              {mode === "login"
                ? "登入後即可保存膚況紀錄、偏好與每一次對話。"
                : "建立會員帳號，讓你的美麗紀錄不遺失。"}
            </p>
          </div>

          <div className="login-mode-switch" role="group" aria-label="登入或註冊">
            <button
              type="button"
              className={mode === "login" ? "is-active" : ""}
              aria-pressed={mode === "login"}
              onClick={() => changeMode("login")}
            >
              登入
            </button>
            <button
              type="button"
              className={mode === "register" ? "is-active" : ""}
              aria-pressed={mode === "register"}
              onClick={() => changeMode("register")}
            >
              註冊
            </button>
          </div>

          <label>
            會員帳號
            <input
              value={username}
              onChange={(event) => {
                setUsername(event.target.value);
                setError("");
              }}
              autoComplete="username"
              maxLength={40}
              placeholder="請輸入會員帳號"
              required
            />
          </label>

          {mode === "register" ? (
            <label>
              Email
              <input
                type="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setError("");
                }}
                autoComplete="email"
                maxLength={254}
                placeholder="用於接收驗證碼"
                disabled={registerStep === "verification"}
                required
              />
            </label>
          ) : null}

          <label>
            會員密碼
            <input
              type="password"
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
                setError("");
              }}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              maxLength={72}
              placeholder="至少 8 個字元"
              required
            />
          </label>

          {mode === "register" ? (
            <label>
              再次輸入密碼
              <input
                type="password"
                value={confirmPassword}
                onChange={(event) => {
                  setConfirmPassword(event.target.value);
                  setError("");
                }}
                autoComplete="new-password"
                maxLength={72}
                required
              />
            </label>
          ) : null}

          {mode === "register" && registerStep === "verification" ? (
            <label>
              Email 驗證碼
              <input
                value={verificationCode}
                onChange={(event) => {
                  setVerificationCode(event.target.value);
                  setError("");
                }}
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={16}
                placeholder="請查看信箱"
                required
              />
            </label>
          ) : null}

          {error ? <p className="login-error" role="alert">{error}</p> : null}

          <button className="glossy-primary" type="submit" disabled={submitting}>
            {submitting
              ? "處理中…"
              : mode === "login"
                ? "登入 BLINK AI"
                : registerStep === "details"
                  ? "寄送 Email 驗證碼"
                  : "驗證並建立會員帳號"}
          </button>

          {mode === "register" && registerStep === "verification" ? (
            <button
              className="text-button"
              type="button"
              onClick={() => {
                setRegisterStep("details");
                setRegistrationRequestId("");
                setVerificationCode("");
                setError("");
              }}
            >
              修改 Email 或重新寄送
            </button>
          ) : null}

          {mode === "login" ? (
            <Link className="text-button forgot-password-button" href="/login/forgot-password">
              忘記密碼？
            </Link>
          ) : null}

          <div className="login-divider"><span>或使用快速登入</span></div>

          <div className="login-provider-actions">
            <button type="button" onClick={() => startProviderLogin("google")}>
              Google
            </button>
            <button type="button" onClick={() => startProviderLogin("line")}>
              LINE
            </button>
          </div>

          <Link className="text-button" href="/">先回首頁</Link>
        </form>
      </section>
    </main>
  );
}
