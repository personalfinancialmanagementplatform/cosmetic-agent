"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { Icon } from "@/components/Icon";
import { browserMemberAuthUrl } from "@/lib/api-origin";
import { getCurrentAuthIdentity } from "@/lib/auth-client";

const POST_LOGIN_REDIRECT_KEY = "blink_post_login_redirect";

const USERNAME_PATTERN = /^[a-z0-9._]{4,20}$/;

type FormMode = "login" | "register";
type TouchedState = {
  email: boolean;
  username: boolean;
  password: boolean;
  confirmPassword: boolean;
};

function normalizeUsername(value: string): string {
  return value.trim().toLowerCase().replace(/^@/, "");
}

function safeNextPath(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//")) {
    return "/";
  }
  return value;
}

function validateUsername(value: string): string {
  const normalized = normalizeUsername(value);
  if (!USERNAME_PATTERN.test(normalized)) {
    return "請輸入 4–20 個字元，只能使用小寫英文字母、數字、句點與底線";
  }
  if (normalized.startsWith(".") || normalized.endsWith(".")) {
    return "會員帳號不能以句點開頭或結尾";
  }
  if (normalized.includes("..")) {
    return "會員帳號不能包含連續句點";
  }
  return "";
}

function validateEmail(value: string): string {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim())
    ? ""
    : "Email 格式不正確";
}

function validatePassword(value: string, mode: FormMode): string {
  if (!value) {
    return "請輸入會員密碼";
  }
  if (mode === "login") {
    return "";
  }
  if (value.length < 8) {
    return "會員密碼至少需要 8 個字元";
  }
  if (value.length > 72) {
    return "會員密碼不可超過 72 個字元";
  }
  if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) {
    return "會員密碼需同時包含英文字母與數字";
  }
  return "";
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const result = (await response.json()) as { detail?: string };
    return result.detail || "操作失敗，請稍後再試";
  } catch {
    return "操作失敗，請稍後再試";
  }
}

export default function LoginPage() {
  const router = useRouter();
  const [nextPath, setNextPath] = useState("/");
  const [mode, setMode] = useState<FormMode>("login");
  const [email, setEmail] = useState("");
  const [verificationCode, setVerificationCode] = useState("");
  const [registrationRequestId, setRegistrationRequestId] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [touched, setTouched] = useState<TouchedState>({
    email: false,
    username: false,
    password: false,
    confirmPassword: false,
  });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const searchParams = new URLSearchParams(window.location.search);
    const requestedPath = safeNextPath(searchParams.get("next"));
    setNextPath(requestedPath);
    if (searchParams.get("oauth_error") === "session_not_created") {
      setError("LINE／Google 已完成驗證，但登入狀態沒有成功保存，請再試一次。");
    }

    async function redirectAuthenticatedUser() {
      try {
        const identity = await getCurrentAuthIdentity({ force: true });
        if (!cancelled && identity) {
          router.replace(requestedPath);
        }
      } catch {
        // 後端暫時無法連線時保留登入頁，讓使用者稍後重試。
      }
    }

    void redirectAuthenticatedUser();
    return () => {
      cancelled = true;
    };
  }, [router]);

  const emailError = mode === "register" && touched.email
    ? validateEmail(email)
    : "";
  const usernameError = touched.username ? validateUsername(username) : "";
  const passwordError = touched.password
    ? validatePassword(password, mode)
    : "";
  const confirmPasswordError =
    mode === "register" &&
    touched.confirmPassword &&
    confirmPassword !== password
      ? "兩次輸入的會員密碼不一致"
      : "";

  function changeMode(nextMode: FormMode) {
    setMode(nextMode);
    setEmail("");
    setVerificationCode("");
    setRegistrationRequestId("");
    setPassword("");
    setConfirmPassword("");
    setTouched({
      email: false,
      username: false,
      password: false,
      confirmPassword: false,
    });
    setError("");
    setNotice("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextTouched = {
      email: mode === "register",
      username: true,
      password: true,
      confirmPassword: mode === "register",
    };
    setTouched(nextTouched);
    setError("");

    const nextUsernameError = validateUsername(username);
    const nextEmailError = mode === "register" ? validateEmail(email) : "";
    const nextPasswordError = validatePassword(password, mode);
    const nextConfirmPasswordError =
      mode === "register" && confirmPassword !== password
        ? "兩次輸入的會員密碼不一致"
        : "";

    if (
      nextUsernameError ||
      nextEmailError ||
      nextPasswordError ||
      nextConfirmPasswordError
    ) {
      return;
    }

    setSubmitting(true);
    try {
      if (mode === "register" && !registrationRequestId) {
        const requestResponse = await fetch(
          browserMemberAuthUrl("/password/register/request"),
          {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: email.trim().toLowerCase() }),
          },
        );
        if (!requestResponse.ok) {
          throw new Error(await readErrorMessage(requestResponse));
        }
        const requestData = (await requestResponse.json()) as {
          request_id?: string;
        };
        if (!requestData.request_id) {
          throw new Error("驗證服務未回傳 request_id");
        }
        setRegistrationRequestId(requestData.request_id);
        setNotice("驗證碼已寄出，請查看信箱後輸入 6 位數驗證碼。");
        return;
      }
      if (mode === "register" && verificationCode.length !== 6) {
        setError("請輸入 6 位數 Email 驗證碼");
        return;
      }
      const endpoint =
        mode === "register"
          ? "/password/register/confirm"
          : "/password/login";
      const response = await fetch(browserMemberAuthUrl(endpoint), {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          ...(mode === "register"
            ? {
                request_id: registrationRequestId,
                email: email.trim().toLowerCase(),
                code: verificationCode.trim(),
              }
            : {}),
          username: normalizeUsername(username),
          password,
        }),
      });

      if (!response.ok) {
        throw new Error(await readErrorMessage(response));
      }

      const data = (await response.json()) as {
        user_id?: string;
        username?: string;
      };
      const userId = data.user_id?.trim();
      if (!userId) {
        throw new Error("登入服務未回傳 user_id");
      }

      router.replace(nextPath);
    } catch (loginError) {
      setError(
        loginError instanceof Error
          ? loginError.message
          : mode === "register"
            ? "建立會員帳號失敗"
            : "登入失敗",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-page" data-mode={mode}>
      <section className="login-window login-window-single" data-mode={mode}>
        <form
          className="login-form login-form-single" data-mode={mode}
          onSubmit={submit}
          noValidate
        >
          <div className="login-heading">
            <span className="eyebrow-badge">
              {mode === "register" ? "JOIN BLINK AI" : "WELCOME BACK"}
            </span>

            <h1>
              {mode === "register" ? "建立" : "登入"}{" "}
              <em>BLINK AI</em>
            </h1>

            <p className="login-description">
              {mode === "register"
                ? "建立專屬會員帳號，保存你的膚況紀錄與個人化推薦。"
                : "登入後即可保存你的膚況紀錄、消費偏好與個人化推薦。"}
            </p>
          </div>

          <label>
            會員帳號
            <input
              type="text"
              value={username}
              onChange={(event) => {
                setUsername(
                  event.target.value.toLowerCase().replace(/^@/, ""),
                );
                if (error) {
                  setError("");
                }
              }}
              onBlur={() =>
                setTouched((current) => ({ ...current, username: true }))
              }
              placeholder="例如：user1234"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={20}
              aria-invalid={Boolean(usernameError)}
              aria-describedby="username-help"
              required
            />
            <span
              id="username-help"
              className={`login-field-hint${usernameError ? " is-error" : ""}`}
            >
              {usernameError ||
                "4–20 個字元，可使用小寫英文字母、數字、句點與底線"}
            </span>
          </label>

          {mode === "register" ? (
            <label>
              Email
              <input
                type="email"
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setRegistrationRequestId("");
                  setVerificationCode("");
                  setNotice("");
                }}
                onBlur={() =>
                  setTouched((current) => ({ ...current, email: true }))
                }
                placeholder="請輸入可收信的 Email"
                autoComplete="email"
                aria-invalid={Boolean(emailError)}
                required
              />
              <span className={`login-field-hint${emailError ? " is-error" : ""}`}>
                {emailError || "驗證成功後才會建立會員帳號"}
              </span>
            </label>
          ) : null}

          <label>
            BLINK AI 會員密碼
            <input
              type="password"
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
                if (error) {
                  setError("");
                }
              }}
              onBlur={() =>
                setTouched((current) => ({ ...current, password: true }))
              }
              placeholder="請輸入會員密碼"
              autoComplete={
                mode === "register" ? "new-password" : "current-password"
              }
              maxLength={72}
              aria-invalid={Boolean(passwordError)}
              aria-describedby={mode === "register" ? "password-help" : undefined}
              required
            />
            {mode === "register" ? (
              <span
                id="password-help"
                className={`login-field-hint${passwordError ? " is-error" : ""}`}
              >
                {passwordError || "至少 8 個字元，需同時包含英文字母與數字"}
              </span>
            ) : passwordError ? (
              <span className="login-field-hint is-error">{passwordError}</span>
            ) : null}
          </label>

          {mode === "register" ? (
            <>
              <label>
                再次輸入會員密碼
              <input
                type="password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                onBlur={() =>
                  setTouched((current) => ({
                    ...current,
                    confirmPassword: true,
                  }))
                }
                placeholder="請再次輸入會員密碼"
                autoComplete="new-password"
                maxLength={72}
                aria-invalid={Boolean(confirmPasswordError)}
                required
              />
              {confirmPasswordError ? (
                <span className="login-field-hint is-error">
                  {confirmPasswordError}
                </span>
              ) : null}
              </label>
              {registrationRequestId ? (
                <label>
                  Email 驗證碼
                  <input
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    value={verificationCode}
                    onChange={(event) =>
                      setVerificationCode(event.target.value.replace(/\D/g, ""))
                    }
                    placeholder="請輸入 6 位數驗證碼"
                    autoComplete="one-time-code"
                    required
                  />
                </label>
              ) : null}
            </>
          ) : null}

          {notice ? <p className="login-success" role="status">{notice}</p> : null}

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
              ? mode === "register"
                ? registrationRequestId ? "建立中…" : "寄送中…"
                : "登入中…"
              : mode === "register"
                ? registrationRequestId ? "驗證並建立會員帳號" : "寄送 Email 驗證碼"
                : "登入"}
          </button>

          {mode === "login" ? (
            <button
              type="button"
              className="text-button forgot-password-button"
              onClick={() => router.push("/login/forgot-password")}
            >
              忘記密碼？
            </button>
          ) : null}

          <div className="login-divider">
            <span>使用快捷登入</span>
          </div>

          <button
            className="social-login line-login"
            type="button"
            onClick={() => {
              window.sessionStorage.setItem(
                POST_LOGIN_REDIRECT_KEY,
                nextPath,
              );
              window.location.href = browserMemberAuthUrl("/line/login");
            }}
          >
            LINE 登入
          </button>

          <button
            className="social-login"
            type="button"
            onClick={() => {
              window.sessionStorage.setItem(
                POST_LOGIN_REDIRECT_KEY,
                nextPath,
              );
              window.location.href = browserMemberAuthUrl("/google/login");
            }}
          >
            Google 登入
          </button>

          <p className="register-link">
            {mode === "register" ? "已經有會員帳號？" : "還沒有會員帳號？"}
            <button
              type="button"
              onClick={() => changeMode(mode === "register" ? "login" : "register")}
            >
              {mode === "register" ? "返回登入" : "立即註冊"}
            </button>
          </p>

        </form>
      </section>
    </main>
  );
}
