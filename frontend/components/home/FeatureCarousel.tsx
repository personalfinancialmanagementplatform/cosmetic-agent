"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon, type IconName } from "@/components/Icon";
import {
  getClosestFeatureIndex,
  updateMobileFeatureDepth,
} from "@/lib/home-carousel";
const knowledgeMapEnabled =
  process.env.NEXT_PUBLIC_KNOWLEDGE_MAP_ENABLED !== "0";
const featureCards: Array<{
  title: string;
  text: string;
  href: string;
  icon: IconName;
  label: string;
  mobileOnly?: boolean;
}> = [
  {
    title: "找產品",
    text: "根據膚況與需求，推薦適合你的產品",
    href: "/chat?flow=product_search&new=1",
    icon: "search",
    label: "PICK",
  },
  {
    title: knowledgeMapEnabled ? "美妝知識地圖" : "膚況紀錄",
    text: knowledgeMapEnabled
      ? "探索膚況、成分與常見藥品名稱的關聯"
      : "記錄今天的膚況，追蹤肌膚變化",
    href: knowledgeMapEnabled
      ? "/knowledge-map"
      : "/chat?flow=skin_record&new=1",
    icon: knowledgeMapEnabled ? "chart" : "clipboard",
    label: knowledgeMapEnabled ? "MAP" : "LOG",
  },
  ...(knowledgeMapEnabled
    ? [
        {
          title: "膚況紀錄",
          text: "記錄並查看每一次的肌膚變化",
          href: "/skin-report",
          icon: "clipboard" as IconName,
          label: "LOG",
          mobileOnly: true,
        },
      ]
    : []),
  {
    title: "膚況諮詢",
    text: "描述你的肌膚問題，讓我們協助整理",
    href: "/chat?flow=skin_consult&new=1",
    icon: "chat",
    label: "ASK",
  },
  {
    title: "每日簽到",
    text: "記下今天的保養狀態，延續你的肌膚習慣",
    href: "/daily-checkin",
    icon: "calendar",
    label: "CHECK",
    mobileOnly: true,
  },
  {
    title: "人格測驗",
    text: "探索你的專屬美妝性格",
    href: "/chat?flow=customer_quiz&new=1",
    icon: "sparkle",
    label: "QUIZ",
    mobileOnly: true,
  },
];
export function FeatureCarousel() {
  const featureTrackRef = useRef<HTMLElement>(null);
  const featureFrameRef = useRef<number | null>(null);
  const activeFeatureIndexRef = useRef(0);
  const [activeFeatureIndex, setActiveFeatureIndex] = useState(0);
  useEffect(() => {
    const track = featureTrackRef.current;

    if (!track) {
      return;
    }

    const mobileQuery = window.matchMedia("(max-width: 768px)");
    const updateCardDepth = () => {
      if (featureFrameRef.current !== null) return;

      featureFrameRef.current = window.requestAnimationFrame(() => {
        featureFrameRef.current = null;
        updateMobileFeatureDepth(track);
        const nextIndex = getClosestFeatureIndex(track);
        if (activeFeatureIndexRef.current !== nextIndex) {
          activeFeatureIndexRef.current = nextIndex;
          setActiveFeatureIndex(nextIndex);
        }
      });
    };

    window.addEventListener("resize", updateCardDepth);
    mobileQuery.addEventListener("change", updateCardDepth);
    updateCardDepth();

    return () => {
      if (featureFrameRef.current !== null) {
        window.cancelAnimationFrame(featureFrameRef.current);
        featureFrameRef.current = null;
      }
      window.removeEventListener("resize", updateCardDepth);
      mobileQuery.removeEventListener("change", updateCardDepth);
    };
  }, []);
  return (
    <>
      <section
        ref={(track) => {
          featureTrackRef.current = track;
          if (track) {
            updateMobileFeatureDepth(track);
          }
        }}
        className="feature-grid"
        aria-label="主要功能"
        onScroll={(event) => {
          const track = event.currentTarget;
          if (featureFrameRef.current !== null) return;

          featureFrameRef.current = window.requestAnimationFrame(() => {
            featureFrameRef.current = null;
            updateMobileFeatureDepth(track);
            const nextIndex = getClosestFeatureIndex(track);
            if (activeFeatureIndexRef.current !== nextIndex) {
              activeFeatureIndexRef.current = nextIndex;
              setActiveFeatureIndex(nextIndex);
            }
          });
        }}
      >
        {featureCards.map((card, index) => (
          <Link
            key={card.title}
            href={card.href}
            className={`feature-card feature-card-${index + 1}${card.mobileOnly ? " feature-card-mobile-only" : ""}${activeFeatureIndex === index ? " is-carousel-active" : ""}`}
            data-feature-card
            aria-label={`${card.title}：${card.text}`}
          >
            <span className="card-sticker">{card.label}</span>

            <span className="card-bow" aria-hidden="true">
              ୨୧
            </span>

            <div className="feature-icon">
              <Icon name={card.icon} className="feature-icon-image" />
            </div>

            <h2>{card.title}</h2>
            <p>{card.text}</p>
          </Link>
        ))}
      </section>
      <div className="home-feature-dots" role="group" aria-label="選擇首頁功能">
        {featureCards.map((card, index) => (
          <button
            key={`feature-dot-${card.title}`}
            type="button"
            className={`home-feature-dot${activeFeatureIndex === index ? " is-active" : ""}`}
            aria-label={`移至${card.title}`}
            aria-current={activeFeatureIndex === index ? "true" : undefined}
            onClick={() => {
              const target =
                featureTrackRef.current?.querySelectorAll<HTMLElement>(
                  "[data-feature-card]",
                )[index];
              target?.scrollIntoView({
                behavior: window.matchMedia("(prefers-reduced-motion: reduce)")
                  .matches
                  ? "auto"
                  : "smooth",
                block: "nearest",
                inline: "center",
              });
              activeFeatureIndexRef.current = index;
              setActiveFeatureIndex(index);
            }}
          />
        ))}
      </div>
    </>
  );
}
