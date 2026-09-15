"use client";

import {
  Suspense,
  useEffect,
} from "react";

import {
  useRouter,
} from "next/navigation";

import {
  writeLocal,
} from "@/lib/storage";
import { API_ORIGIN } from "@/lib/api-origin";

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

  /* =======================================================
  Save Login Identity
  ======================================================= */

  useEffect(() => {
    let cancelled = false;

    async function completeLogin() {
      try {
        const response = await fetch(
          API_ORIGIN + "/api/auth/session",
          {
            credentials: "include",
            cache: "no-store",
          },
        );

        if (!response.ok) {
          throw new Error("Session validation failed");
        }

        const payload = (await response.json()) as {
          account?: {
            user_id?: string;
            username?: string;
            display_name?: string;
            email?: string;
          };
        };
        const account = payload.account ?? (payload as NonNullable<typeof payload.account>);
        const userId = account?.user_id?.trim() ?? "";

        if (!account || !userId) {
          throw new Error("Session user is missing");
        }
        if (cancelled) return;

        writeLocal(USER_ID_KEY, userId);
        writeLocal(
          DISPLAY_NAME_KEY,
          account.display_name?.trim() ||
            account.username?.trim() ||
            "Google user",
        );
        writeLocal(
          EMAIL_KEY,
          account.email?.trim() ?? "",
        );
        writeLocal(AUTH_PROVIDER_KEY, "google");
        window.dispatchEvent(
          new Event("blink-auth-updated"),
        );
        router.replace("/");
      } catch {
        if (!cancelled) {
          router.replace("/login");
        }
      }
    }

    void completeLogin();
    return () => {
      cancelled = true;
    };
  }, [router]);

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
