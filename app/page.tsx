"use client";

import Link from "next/link";
import { Icon } from "@/components/Icon";
import {
  useMemo,
  useState,
} from "react";
import {
  useRouter,
} from "next/navigation";




/* =========================================================
   首頁功能卡
   ========================================================= */

const featureCards: Array<{
  title: string;
  text: string;
  href: string;
  image: string;
  label: string;
}> = [
  {
    title: "找產品",
    text: "根據膚況與需求，推薦適合你的產品",
    href: "/chat?flow=product_search&new=1",
    image: "/home-card-icons/product-search-no-rays-v2.png",
    label: "PICK",
  },
  {
    title: "膚況紀錄",
    text: "記錄今天的膚況，追蹤肌膚變化",
    href: "/chat?flow=skin_record&new=1",
    image: "/home-card-icons/skin-record-three-lines-v3.png",
    label: "LOG",
  },
  {
    title: "膚況諮詢",
    text: "描述你的肌膚問題，讓我們協助整理",
    href: "/chat?flow=skin_consult&new=1",
    image: "/home-card-icons/skin-consult-no-rays-v2.png",
    label: "ASK",
  },
];


/* =========================================================
   Home
   ========================================================= */

export default function HomePage() {
  const router =
    useRouter();


  const [
    message,
    setMessage,
  ] = useState("");


  const [
    assistantMessage,
    setAssistantMessage,
  ] = useState("");


  const [
    loading,
    setLoading,
  ] = useState(false);


  const sessionId =
    useMemo(
      () =>
        `web-${Date.now().toString(
          36,
        )}`,
      [],
    );


  /* =======================================================
     Submit
     ======================================================= */

  function submitMessage() {
    const trimmed =
      message.trim();


    if (
      !trimmed ||
      loading
    ) {
      return;
    }


    router.push(
      `/chat?flow=auto&new=1&message=${encodeURIComponent(
        trimmed,
      )}`,
    );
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
          <span>
            ✦
          </span>

          <span>
            ♡
          </span>

          <span>
            ✦
          </span>
        </div>


        <div className="hero-copy">

          <span className="retro-kicker">
            HELLO!
          </span>


          {/*
           * 不加入 <br />，
           * 讓桌面版保持整句同一行。
           */}

          <h1 className="home-main-title">
            今天有什麼需要{" "}
            <em>
              BLINK AI
            </em>{" "}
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

        {featureCards.map(
          (
            card,
            index,
          ) => (
            <Link
              key={
                card.title
              }
              href={
                card.href
              }
              className={
                `feature-card feature-card-${
                  index + 1
                }`
              }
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
                <img src={card.image} alt="" className="feature-icon-image" />
              </div>


              <h2>
                {card.title}
              </h2>


              <p>
                {card.text}
              </p>


              <span className="feature-action">

                開始對話

                <Icon
                  name="arrow"
                />

              </span>

            </Link>
          ),
        )}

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
            value={
              message
            }
            onChange={(
              event,
            ) =>
              setMessage(
                event.target.value,
              )
            }
            onKeyDown={(
              event,
            ) => {
              if (
                event.key ===
                "Enter"
              ) {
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
            disabled={
              loading
            }
            aria-label="送出需求"
          >

            {loading ? (
              <span className="loading-dot">
                •••
              </span>
            ) : (
              <Icon
                name="send"
              />
            )}

          </button>

        </div>

      </section>

    </div>
  );
}