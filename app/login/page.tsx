"use client";

import {
  FormEvent,
  useState,
} from "react";

import {
  useRouter,
} from "next/navigation";

import {
  Icon,
} from "@/components/Icon";

import {
  writeLocal,
} from "@/lib/storage";

const API_BASE =
  process.env
    .NEXT_PUBLIC_API_BASE_URL ??
  "http://localhost:8010";

const USER_ID_KEY =
  "blink_user_id";

export default function LoginPage() {
  const router =
    useRouter();

  const [
    email,
    setEmail,
  ] =
    useState("");

  const [
    password,
    setPassword,
  ] =
    useState("");

  const [
    error,
    setError,
  ] =
    useState("");

  const [
    submitting,
    setSubmitting,
  ] =
    useState(false);

  async function submit(
    event:
      FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    setError(
      "",
    );

    setSubmitting(
      true,
    );

    try {
      const response =
        await fetch(
          `${API_BASE}/api/auth/identity`,
          {
            method:
              "POST",

            headers: {
              "Content-Type":
                "application/json",
            },

            body:
              JSON.stringify({
                email,
              }),
          },
        );

      if (
        !response.ok
      ) {
        let message =
          "登入失敗，請確認電子信箱後再試一次。";

        try {
          const result =
            await response.json() as {
              detail?: string;
            };

          if (
            result.detail
          ) {
            message =
              result.detail;
          }
        } catch {
          /*
           * 後端沒有回傳 JSON 時，
           * 使用預設錯誤訊息。
           */
        }

        throw new Error(
          message,
        );
      }

      const data =
        await response.json() as {
          user_id?: string;
        };

      const userId =
        data.user_id
          ?.trim();

      if (
        !userId
      ) {
        throw new Error(
          "登入服務未回傳 user_id。",
        );
      }

      /*
       * 與聊天頁 / AppShell
       * 共用同一個登入 user ID。
       */
      writeLocal(
        USER_ID_KEY,
        userId,
      );

      /*
       * 登入成功回首頁。
       */
      router.push(
        "/",
      );
    } catch (
      loginError
    ) {
      setError(
        loginError instanceof
          Error
          ? loginError.message
          : "登入失敗",
      );
    } finally {
      setSubmitting(
        false,
      );
    }
  }

  return (
    <main className="login-page">

      <section className="login-window login-window-single">

        {/* =================================================
            Retro Decoration
        ================================================= */}

        <div
          className="login-deco"
          aria-hidden="true"
        >
          ✦ ♡ ✦
        </div>


        {/* =================================================
            Login Form
        ================================================= */}

        <form
          className="login-form login-form-single"
          onSubmit={
            submit
          }
        >

          <div className="login-heading">

            <span className="eyebrow-badge">
              WELCOME BACK
            </span>


            <h1>
              登入{" "}
              <em>
                BLINK AI
              </em>
            </h1>


            <p className="login-description">
              登入後即可保存你的膚況紀錄、
              消費偏好與個人化推薦。
            </p>

          </div>


          {/* =================================================
              Email
          ================================================= */}

          <label>

            電子信箱

            <input
              type="email"
              value={
                email
              }
              onChange={(
                event,
              ) =>
                setEmail(
                  event.target.value,
                )
              }
              placeholder="name@example.com"
              autoComplete="email"
              required
            />

          </label>


          {/* =================================================
              Password
          ================================================= */}

          <label>

            密碼

            <input
              type="password"
              value={
                password
              }
              onChange={(
                event,
              ) =>
                setPassword(
                  event.target.value,
                )
              }
              placeholder="請輸入密碼"
              autoComplete="current-password"
              required
            />

          </label>


          {/* =================================================
              Error
          ================================================= */}

          {error ? (
            <p
              className="login-error"
              role="alert"
            >
              {error}
            </p>
          ) : null}


          {/* =================================================
              Login Button
          ================================================= */}

          <button
            className="glossy-primary"
            type="submit"
            disabled={
              submitting
            }
          >
            {submitting
              ? "登入中…"
              : "登入"}
          </button>


          {/* =================================================
              Divider
          ================================================= */}

          <div className="login-divider">

            <span>
              快速登入尚未串接
            </span>

          </div>


          {/* =================================================
              Social Login
          ================================================= */}

          <button
            className="social-login line-login"
            type="button"
            onClick={() => {
              window.location.href =
                `${API_BASE}/api/auth/line/login`;
            }}
          >
            LINE 登入
          </button>


          <button
            className="social-login"
            type="button"
            onClick={() => {
              window.location.href =
                `${API_BASE}/api/auth/google/login`;
            }}
          >
            Google 登入
          </button>


          {/* =================================================
              Register
          ================================================= */}

          <p className="register-link">

            還沒有帳號？

            <button
              type="button"
              disabled
            >
              立即註冊
            </button>

          </p>


          {/* =================================================
              Privacy
          ================================================= */}

          <div className="privacy-note">

            <Icon
              name="lock"
            />

            登入後才會載入你的個人膚況與紀錄。

          </div>

        </form>

      </section>

    </main>
  );
}