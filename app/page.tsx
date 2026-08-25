"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { Icon, type IconName } from "@/components/Icon";
import { sendRootMessage, classifyLocally } from "@/lib/api";


/* =========================================================
   首頁功能卡
   ========================================================= */

const featureCards: Array<{
  title: string;
  text: string;
  href: string;
  icon: IconName;
  label: string;
}> = [
  {
    title: "找產品",
    text: "根據膚況與需求，推薦適合你的產品",
    href: "/chat?flow=product_search",
    icon: "search",
    label: "PICK",
  },
  {
    title: "膚況紀錄",
    text: "記錄今天的膚況，追蹤肌膚變化",
    href: "/chat?flow=skin_record",
    icon: "clipboard",
    label: "LOG",
  },
  {
    title: "膚況諮詢",
    text: "描述你的肌膚問題，讓我們協助整理",
    href: "/chat?flow=skin_consult",
    icon: "chat",
    label: "ASK",
  },
];


/* =========================================================
   Root Agent route
   ========================================================= */

const routeMap: Record<string, string> = {
  product_search: "/chat?flow=product_search",
  skin_record: "/chat?flow=skin_record",
  skin_consult: "/chat?flow=skin_consult",
  customer_quiz: "/chat?flow=customer_quiz",
};


/* =========================================================
   Home
   ========================================================= */

export default function HomePage() {
  const router = useRouter();

  const [message, setMessage] = useState("");
  const [assistantMessage, setAssistantMessage] = useState("");
  const [loading, setLoading] = useState(false);


  const sessionId = useMemo(
    () => `web-${Date.now().toString(36)}`,
    [],
  );


  /* =======================================================
     Submit
     ======================================================= */

  function submitMessage() {
    const trimmed = message.trim();
    if (!trimmed || loading) return;
    // 本地快速分類決定 flow，實際對話交給 chat 頁的 MAS（避免主頁等 1 分鐘）
    const route = classifyLocally(trimmed);
    const target = routeMap[route] ?? "/chat?flow=product_search";
    const separator = target.includes("?") ? "&" : "?";
    router.push(`${target}${separator}message=${encodeURIComponent(trimmed)}`);
  }


  /* =======================================================
     Render
     ======================================================= */

  return (
    <div className="content-wrap home-page">

      {/* ===================================================
          Hero
          =================================================== */}

      <section className="home-hero retro-frame">
        <div
          className="hero-sparkles"
          aria-hidden="true"
        >
          <span>✦</span>
          <span>♡</span>
          <span>✦</span>
        </div>


        <div className="hero-copy">
          <span className="retro-kicker">
            HELLO!
          </span>


          <p className="hero-greeting">
            哈囉 👋🏻
          </p>


          {/*
           * 重要：
           * 這裡不要放 <br />
           * 桌機版保持整句同一行。
           */}
          <h1 className="home-main-title">
            今天有什麼需要{" "}
            <em>BLINK AI</em>{" "}
            協助的呢？
          </h1>
        </div>
      </section>


      {/* ===================================================
          功能卡
          =================================================== */}

      <section
        className="feature-grid"
        aria-label="主要功能"
      >
        {featureCards.map((card, index) => (
          <Link
            key={card.title}
            href={card.href}
            className={`feature-card feature-card-${
              index + 1
            }`}
          >
            <span className="card-sticker">
              {card.label}
            </span>


            <span
              className="card-bow"
              aria-hidden="true"
            >
              ୨୧
            </span>


            <div className="feature-icon">
              <Icon name={card.icon} />
            </div>


            <h2>{card.title}</h2>


            <p>{card.text}</p>


            <span className="feature-action">
              開始對話
              <Icon name="arrow" />
            </span>
          </Link>
        ))}
      </section>


      {/* ===================================================
          首頁輸入
          =================================================== */}

      <section className="composer-panel">

        {assistantMessage ? (
          <div className="clarify-bubble">
            {assistantMessage}
          </div>
        ) : null}


        <div className="composer-row">
          <input
            value={message}
            onChange={(event) =>
              setMessage(event.target.value)
            }
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                void submitMessage();
              }
            }}
            placeholder="請輸入您的需求……"
            aria-label="輸入需求"
          />


          <button
            type="button"
            onClick={() =>
              void submitMessage()
            }
            disabled={loading}
            aria-label="送出需求"
          >
            {loading ? (
              <span className="loading-dot">
                •••
              </span>
            ) : (
              <Icon name="send" />
            )}
          </button>
        </div>

      </section>
    </div>
  );
}