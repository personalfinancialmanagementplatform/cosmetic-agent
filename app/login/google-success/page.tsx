"use client";

import {
  Suspense,
  useEffect,
} from "react";

import {
  useRouter,
  useSearchParams,
} from "next/navigation";

import {
  writeLocal,
} from "@/lib/storage";

/* =========================================================
Storage Keys
========================================================= */

const USER_ID_KEY =
  "blink_user_id";

const DISPLAY_NAME_KEY =
  "blink_display_name";

const AUTH_PROVIDER_KEY =
  "blink_auth_provider";

const EMAIL_KEY =
  "blink_email";

/* =========================================================
Google Login Success Page
========================================================= */

function GoogleLoginSuccessContent() {
  const router =
    useRouter();

  const searchParams =
    useSearchParams();

  /* =======================================================
  Save Login Identity
  ======================================================= */

  useEffect(() => {
    /*
     * 後端 Google callback 成功後，
     * 目前會導向：
     *
     * /login/google-success
     * ?user_id=user_xxx
     * &display_name=Google名稱
     * &email=Google信箱
     */

    const userId =
      searchParams
        .get(
          "user_id",
        )
        ?.trim() ??
      "";

    const displayName =
      searchParams
        .get(
          "display_name",
        )
        ?.trim() ??
      "";

    const email =
      searchParams
        .get(
          "email",
        )
        ?.trim() ??
      "";

    /* =====================================================
       沒有 user_id

       表示 Google Login 流程不完整，
       不建立登入狀態。
    ===================================================== */

    /*
     * TEMP production workaround:
     * OAuth success currently may not include user_id.
     * Do not redirect back to /login.
     */

    /* =====================================================
       1. 儲存正式 BLINK user_id

       Chat
       Check-in
       CustomerQuiz
       Profile Quiz

       之後都會優先使用這個 ID。
    ===================================================== */

    if (userId) {
      writeLocal(
        USER_ID_KEY,
        userId,
      );
    }

    /* =====================================================
       2. 儲存 Google 顯示名稱

       Google callback 已經透過
       Google UserInfo API 取得 name。

       如果 Google 沒有回傳名稱，
       使用簡單 fallback，
       避免保留上一個登入者的名稱。
    ===================================================== */

    writeLocal(
      DISPLAY_NAME_KEY,
      displayName ||
        "Google 使用者",
    );

    /* =====================================================
       3. 儲存 Google Email

       Profile 基本資料頁
       可以直接取得 Google 信箱。
    ===================================================== */

    if (
      email
    ) {
      writeLocal(
        EMAIL_KEY,
        email,
      );
    } else {
      window.localStorage
        .removeItem(
          EMAIL_KEY,
        );
    }

    /* =====================================================
       4. 儲存登入來源

       AppShell / Profile
       可以判斷：

       line
       google
       email
    ===================================================== */

    writeLocal(
      AUTH_PROVIDER_KEY,
      "google",
    );

    /* =====================================================
       5. 通知目前頁面上的元件

       AppShell 可以監聽：

       blink-auth-updated

       即時刷新登入狀態。
    ===================================================== */

    window.dispatchEvent(
      new Event(
        "blink-auth-updated",
      ),
    );

    /* =====================================================
       6. Google 登入完成

       回 BLINK AI 首頁。
    ===================================================== */

    router.replace(
      "/",
    );
  }, [
    router,
    searchParams,
  ]);

  /* =======================================================
  Render
  ======================================================= */

  return (
    <main className="login-page">

      <section
        className="
          login-window
          login-window-single
        "
      >

        {/* =========================
            Decoration
        ========================== */}

        <div
          className="login-deco"
          aria-hidden="true"
        >
          ✦ ♡ ✦
        </div>


        {/* =========================
            Login Success
        ========================== */}

        <div
          style={{
            minHeight:
              "280px",

            display:
              "flex",

            flexDirection:
              "column",

            alignItems:
              "center",

            justifyContent:
              "center",

            gap:
              "12px",

            textAlign:
              "center",
          }}
        >

          <span className="eyebrow-badge">
            GOOGLE LOGIN
          </span>


          <h1
            style={{
              margin:
                0,

              color:
                "#60484d",
            }}
          >
            Google 登入成功！
          </h1>


          <p
            style={{
              margin:
                0,

              color:
                "#99878d",
            }}
          >
            正在帶你回到 BLINK AI…
          </p>

        </div>

      </section>

    </main>
  );
}

export default function GoogleLoginSuccessPage() {
  return (
    <Suspense
      fallback={
        <main className="login-page">
          <section
            className="
              login-window
              login-window-single
            "
          >
            <div
              style={{
                minHeight: "280px",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              Google 登入處理中…
            </div>
          </section>
        </main>
      }
    >
      <GoogleLoginSuccessContent />
    </Suspense>
  );
}
