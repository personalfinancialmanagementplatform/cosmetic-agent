"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import {
  requestEmailRegistration,
  confirmEmailRegistration,
} from "@/lib/account-api";
import { browserMemberAuthUrl, isLoopbackHostname } from "@/lib/api-origin";
import { getCurrentAuthIdentity } from "@/lib/auth-client";
import { safeNextPath as normalizeNextPath } from "@/lib/safe-next-path";

const POST_LOGIN_REDIRECT_KEY = "blink_post_login_redirect";

type Mode = "login" | "register";
type Provider = "google" | "line";

function safeNextPath(): string {
  if (typeof window === "undefined") return "/";
  const candidate =
    new URLSearchParams(window.location.search).get("next") || "/";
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
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [registration, setRegistration] = useState<{
    requestId: string;
    minutes: number;
  } | null>(null);
  const inFlight = useRef(false);

  function changeMode(nextMode: Mode) {
    if (inFlight.current) return;
    setRegistration(null);
    setCode("");
    setMode(nextMode);
    setPassword("");
    setConfirmPassword("");
    setError("");
  }

  const stopProviderMonitor = useRef<(() => void) | null>(null);

  useEffect(() => () => stopProviderMonitor.current?.(), []);

  function startProviderLogin(provider: Provider) {
    if (inFlight.current) return;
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
    if (inFlight.current) return;
    setError("");

    const normalizedUsername = username.trim();
    if (!normalizedUsername) {
      setError("請輸入會員帳號");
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

    if (mode === "register") {
      if (
        !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) ||
        email.trim().length > 254
      ) {
        setError("請輸入有效的 Email");
        return;
      }
      if (
        !/^[a-z0-9._]{4,20}$/.test(normalizedUsername) ||
        normalizedUsername.startsWith(".") ||
        normalizedUsername.endsWith(".") ||
        normalizedUsername.includes("..")
      ) {
        setError(
          "帳號須為 4–20 個小寫英文字母、數字、句點或底線，句點不可連續或在頭尾",
        );
        return;
      }
      if (
        password.length > 72 ||
        !/\p{L}/u.test(password) ||
        !/\d/.test(password)
      ) {
        setError("密碼須為 8–72 個字元，包含字母與數字");
        return;
      }
      if (registration && !/^[0-9]{6}$/.test(code.trim())) {
        setError("請輸入信件中的 6 位數驗證碼");
        return;
      }
    }

    inFlight.current = true;
    setSubmitting(true);
    try {
      if (mode === "register") {
        if (!registration) {
          const result = await requestEmailRegistration(
            email.trim().toLowerCase(),
          );
          setRegistration({
            requestId: result.request_id,
            minutes: Math.ceil(result.expires_in_seconds / 60),
          });
          return;
        }
        await confirmEmailRegistration(
          registration.requestId,
          code.trim(),
          normalizedUsername,
          password,
        );
      } else {
        const response = await fetch(browserMemberAuthUrl("/password/login"), {
          method: "POST",
          credentials: "include",
          cache: "no-store",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username: normalizedUsername, password }),
        });
        if (!response.ok) throw new Error(await readError(response));
      }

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
      inFlight.current = false;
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
                : "先驗證 Email，再建立會員帳號，保存你的美麗紀錄。"}
            </p>
          </div>

          <div
            className="login-mode-switch"
            role="group"
            aria-label="登入或註冊"
          >
            <button
              type="button"
              disabled={submitting}
              className={mode === "login" ? "is-active" : ""}
              aria-pressed={mode === "login"}
              onClick={() => changeMode("login")}
            >
              登入
            </button>
            <button
              type="button"
              disabled={submitting}
              className={mode === "register" ? "is-active" : ""}
              aria-pressed={mode === "register"}
              onClick={() => changeMode("register")}
            >
              註冊
            </button>
          </div>

          {mode === "register" ? (
            <label>
              Email
              <input
                type="email"
                autoComplete="email"
                maxLength={254}
                required
                value={email}
                disabled={submitting || Boolean(registration)}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setError("");
                }}
                placeholder="用來接收驗證碼與找回密碼"
              />
            </label>
          ) : null}

          <label>
            會員帳號
            <input
              disabled={submitting}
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

          <label>
            會員密碼
            <input
              type="password"
              disabled={submitting}
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
                setError("");
              }}
              autoComplete={
                mode === "login" ? "current-password" : "new-password"
              }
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
                disabled={submitting}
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

          {mode === "register" && registration ? (
            <>
              <p role="status">
                若此 Email 可註冊，將收到驗證信；驗證碼 {registration.minutes}{" "}
                分鐘內有效。若未收到，請查看垃圾郵件，或使用登入／忘記密碼。
              </p>
              <label>
                Email 驗證碼
                <input
                  value={code}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  required
                  disabled={submitting}
                  onChange={(event) => {
                    setCode(event.target.value.replace(/[^0-9]/g, ""));
                    setError("");
                  }}
                  placeholder="6 位數驗證碼"
                />
              </label>
              <button
                type="button"
                className="text-button"
                disabled={submitting}
                onClick={() => {
                  if (!inFlight.current) {
                    setRegistration(null);
                    setCode("");
                    setError("");
                  }
                }}
              >
                修改 Email 或重新取得驗證碼
              </button>
            </>
          ) : null}

          {error ? (
            <p className="login-error" role="alert">
              {error}
            </p>
          ) : null}

          <button
            className="glossy-primary"
            type="submit"
            disabled={submitting}
          >
            {submitting
              ? "處理中…"
              : mode === "login"
                ? "登入 BLINK AI"
                : registration
                  ? "驗證並建立會員帳號"
                  : "寄送 Email 驗證碼"}
          </button>

          {mode === "login" ? (
            <Link
              className="text-button forgot-password-button"
              href="/login/forgot-password"
            >
              忘記密碼？
            </Link>
          ) : null}

          <div className="login-divider">
            <span>或使用快速登入</span>
          </div>

          <div className="login-provider-actions">
            <button
              type="button"
              disabled={submitting}
              onClick={() => startProviderLogin("google")}
            >
              Google
            </button>
            <button
              type="button"
              disabled={submitting}
              onClick={() => startProviderLogin("line")}
            >
              LINE
            </button>
          </div>

          <Link className="text-button" href="/">
            先回首頁
          </Link>
        </form>
      </section>
    </main>
  );
}
