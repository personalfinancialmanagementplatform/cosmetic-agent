"use client";

import { Icon } from "@/components/Icon";
import { FeatureCarousel } from "@/components/home/FeatureCarousel";
import { useHomeWeather } from "@/hooks/use-home-weather";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

import styles from "./HomePersonalityQuizFab.module.css";

export default function HomePage() {
  const router = useRouter();
  const { weather, weatherError, refreshWeather } = useHomeWeather();

  const [message, setMessage] = useState("");
  const [assistantMessage] = useState("");
  const [loading] = useState(false);

  const homePageRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const page = homePageRef.current;
    const viewport = window.visualViewport;

    if (!page || !viewport) return;

    const updateKeyboardInset = () => {
      const composerInputFocused =
        document.activeElement instanceof HTMLInputElement &&
        page.contains(document.activeElement);
      const inset = composerInputFocused
        ? Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop)
        : 0;
      page.style.setProperty("--home-keyboard-inset", `${Math.round(inset)}px`);
    };

    viewport.addEventListener("resize", updateKeyboardInset);
    viewport.addEventListener("scroll", updateKeyboardInset);
    page.addEventListener("focusin", updateKeyboardInset);
    page.addEventListener("focusout", updateKeyboardInset);
    updateKeyboardInset();

    return () => {
      viewport.removeEventListener("resize", updateKeyboardInset);
      viewport.removeEventListener("scroll", updateKeyboardInset);
      page.removeEventListener("focusin", updateKeyboardInset);
      page.removeEventListener("focusout", updateKeyboardInset);
      page.style.removeProperty("--home-keyboard-inset");
    };
  }, []);

  /* =======================================================
     Submit
     ======================================================= */

  function submitMessage() {
    const trimmed = message.trim();

    if (!trimmed || loading) {
      return;
    }

    router.push(`/chat?flow=auto&new=1&message=${encodeURIComponent(trimmed)}`);
  }

  /* =======================================================
     Render
     ======================================================= */

  return (
    <div
      ref={homePageRef}
      className={`content-wrap home-page ${styles.homePage}`}
    >
      {/* ===================================================
          Hero
          =================================================== */}

      <div className="home-hero-layout">
        <section className="home-hero home-greeting-card retro-frame">
          <div className="hero-sparkles" aria-hidden="true">
            <span>✦</span>
            <span>♡</span>
            <span>✦</span>
          </div>

          <div className="hero-copy">
            <h1 className="home-main-title home-brand-title">
              <span className="home-brand-primary home-slogan-desktop">
                今天有什麼需要協助的呢
              </span>
              <span className="home-brand-primary home-slogan-mobile">
                有什麼需要協助的呢？
              </span>
            </h1>
          </div>
        </section>

        {weather ? (
          <aside
            className="hero-weather home-weather-card retro-frame"
            aria-label={
              "今日天氣：" +
              weather.location +
              " " +
              weather.temperature +
              " 度、" +
              weather.condition +
              "、濕度 " +
              weather.humidity +
              "%、紫外線 " +
              weather.uv +
              "、降雨 " +
              weather.rain +
              "%"
            }
          >
            <div className="home-weather-current">
              <span className="hero-weather-icon" aria-hidden="true">
                {weather.icon}
              </span>
              <strong>{weather.temperature}°</strong>
              <span className="home-weather-condition">
                {weather.condition}
              </span>
            </div>

            <div className="home-weather-metrics">
              <div className="home-weather-metric">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M12 2.5S5.5 10 5.5 15a6.5 6.5 0 0 0 13 0C18.5 10 12 2.5 12 2.5Z" />
                  <path d="M9 15.2a3.2 3.2 0 0 0 3.2 3.2" />
                </svg>
                <span>
                  <b>濕度</b>
                  <strong>{weather.humidity}%</strong>
                </span>
              </div>
              <div className="home-weather-metric">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6 19 19M19 5l-1.4 1.4M6.4 17.6 5 19" />
                </svg>
                <span>
                  <b>UV</b>
                  <strong>{weather.uv}</strong>
                </span>
              </div>
              <div className="home-weather-metric">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M6.5 16.5h11a4 4 0 0 0 .4-8A6 6 0 0 0 6.7 7.2a4.7 4.7 0 0 0-.2 9.3Z" />
                  <path d="m8 18-1 3M12 18l-1 3M16 18l-1 3" />
                </svg>
                <span>
                  <b>降雨</b>
                  <strong>{weather.rain}%</strong>
                </span>
              </div>
            </div>

            <div className="home-weather-advice">
              <span className="home-weather-advice-copy">
                <b>今日保養建議</b>
                <p>{weather.advice}</p>
              </span>
            </div>
          </aside>
        ) : weatherError ? (
          <aside
            className="hero-weather home-weather-card home-weather-state retro-frame"
            aria-label={weatherError}
            role="status"
            aria-live="polite"
          >
            <button
              type="button"
              className="home-weather-location-button"
              onClick={refreshWeather}
            >
              重新取得臺北市天氣
            </button>
            <p>{weatherError}</p>
          </aside>
        ) : (
          <aside
            className="hero-weather home-weather-card home-weather-state retro-frame"
            aria-label="正在取得臺北市天氣資訊"
            role="status"
            aria-live="polite"
          >
            <p>正在取得臺北市天氣與保養建議…</p>
          </aside>
        )}
      </div>

      {/* ===================================================
          功能卡
          =================================================== */}

      <FeatureCarousel />

      {/* ===================================================
          首頁輸入
          =================================================== */}

      <section className="composer-panel">
        {assistantMessage ? (
          <div className="clarify-bubble">{assistantMessage}</div>
        ) : null}

        <div className="composer-row">
          <input
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                submitMessage();
              }
            }}
            placeholder="請輸入您的需求"
            aria-label="請輸入您的需求"
          />

          <button
            type="button"
            onClick={submitMessage}
            disabled={loading || !message.trim()}
            aria-label="送出需求"
          >
            {loading ? (
              <span className="loading-dot">•••</span>
            ) : (
              <Icon name="send" />
            )}
          </button>
        </div>
      </section>
    </div>
  );
}
