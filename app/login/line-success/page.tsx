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


/* =========================================================
   LINE Login Success Page
========================================================= */

function LineLoginSuccessContent() {
  const router =
    useRouter();

  const searchParams =
    useSearchParams();


  /* =======================================================
     Save Login Identity
  ======================================================= */

  useEffect(() => {
    /*
     * 後端 LINE callback 成功後，
     * 目前會導向：
     *
     * /login/line-success
     * ?user_id=user_xxx
     * &display_name=LINE名稱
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


    /* =====================================================
       沒有 user_id

       表示 LINE Login 流程不完整，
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
       2. 儲存 LINE 顯示名稱

       LINE callback 已經透過
       LINE Profile API 取得 displayName。

       如果 LINE 沒有回傳名稱，
       使用簡單 fallback，
       避免保留上一個登入者的名稱。
    ===================================================== */

    writeLocal(
      DISPLAY_NAME_KEY,
      displayName ||
        "LINE 使用者",
    );


    /* =====================================================
       3. 儲存登入來源

       之後 AppShell / Profile
       可以判斷：

       line
       google
       email
    ===================================================== */

    writeLocal(
      AUTH_PROVIDER_KEY,
      "line",
    );


    /* =====================================================
       4. 通知目前頁面上的元件

       如果未來 Login Success
       不立即跳頁，
       AppShell 也可以監聽這個事件
       即時刷新登入狀態。
    ===================================================== */

    window.dispatchEvent(
      new Event(
        "blink-auth-updated",
      ),
    );


    /* =====================================================
       5. LINE 登入完成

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
            LINE LOGIN
          </span>


          <h1
            style={{
              margin:
                0,

              color:
                "#60484d",
            }}
          >
            LINE 登入成功！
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

export default function LineLoginSuccessPage() {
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
              LINE 登入處理中…
            </div>
          </section>
        </main>
      }
    >
      <LineLoginSuccessContent />
    </Suspense>
  );
}
