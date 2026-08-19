"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { BlinkGirlSticker } from "@/components/Illustrations";
import { Icon, type IconName } from "@/components/Icon";
import { sendRootMessage } from "@/lib/api";

const featureCards: Array<{
  title: string;
  text: string;
  href: string;
  icon: IconName;
  label: string;
}> = [
  { title: "找產品", text: "根據膚況與需求，推薦適合你的產品", href: "/products", icon: "search", label: "PICK" },
  { title: "膚況紀錄", text: "記錄今天的膚況，追蹤肌膚變化", href: "/skin-record?message=cycle_skin_tracking", icon: "clipboard", label: "LOG" },
  { title: "膚況諮詢", text: "描述你的肌膚問題，讓我們協助整理", href: "/skin-consult", icon: "chat", label: "ASK" }
];

const routeMap = {
  product_search: "/products",
  skin_record: "/skin-record",
  skin_consult: "/skin-consult"
} as const;

export default function HomePage() {
  const router = useRouter();
  const [message, setMessage] = useState("");
  const [assistantMessage, setAssistantMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const sessionId = useMemo(() => `web-${Date.now().toString(36)}`, []);

  async function submitMessage() {
    const trimmed = message.trim();
    if (!trimmed || loading) return;

    setLoading(true);
    setAssistantMessage("");
    try {
      const response = await sendRootMessage({
        message: trimmed,
        sessionId,
        token: "replace-with-better-auth-token"
      });

      if (response.route === "clarify") {
        setAssistantMessage(response.reply);
        return;
      }

      const target = routeMap[response.route];
      const params = new URLSearchParams({ message: trimmed });
      if (response.route === "skin_record") params.set("session_id", sessionId);
      router.push(`${target}?${params.toString()}`);
    } catch {
      setAssistantMessage("目前連線不穩定，請稍後再試一次。");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="content-wrap home-page">
      <section className="home-hero retro-frame">
        <div className="hero-sparkles" aria-hidden="true"><span>✦</span><span>♡</span><span>✦</span></div>
        <div className="hero-copy">
          <span className="retro-kicker">HELLO, BEAUTY!</span>
          <p className="hero-greeting">哈囉 👋🏻</p>
          <h1>今天有什麼需要<br/><em>BLINK AI</em> 協助的呢？</h1>
          <p className="hero-subtitle">找產品、記錄膚況、整理肌膚問題，都可以從這裡開始。</p>
        </div>
        <BlinkGirlSticker/>
      </section>

      <section className="feature-grid" aria-label="主要功能">
        {featureCards.map((card, index) => (
          <Link key={card.title} href={card.href} className={`feature-card feature-card-${index + 1}`}>
            <span className="card-sticker">{card.label}</span>
            <span className="card-bow" aria-hidden="true">୨୧</span>
            <div className="feature-icon"><Icon name={card.icon}/></div>
            <h2>{card.title}</h2>
            <p>{card.text}</p>
            <span className="feature-action">開始使用 <Icon name="arrow"/></span>
          </Link>
        ))}
      </section>

      <section className="composer-panel">
        <span className="composer-label">ASK BLINK</span>
        {assistantMessage ? <div className="clarify-bubble">{assistantMessage}</div> : null}
        <div className="composer-row">
          <input
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            onKeyDown={(event) => event.key === "Enter" && submitMessage()}
            placeholder="請輸入您的需求……"
            aria-label="輸入需求"
          />
          <button type="button" onClick={submitMessage} disabled={loading} aria-label="送出需求">
            {loading ? <span className="loading-dot">•••</span> : <Icon name="send"/>}
          </button>
        </div>
        <div className="prompt-examples">
          <button onClick={() => setMessage("想找適合油肌的清爽保濕產品")}>油肌保濕產品</button>
          <button onClick={() => setMessage("我今天下巴長痘痘，想記錄一下")}>記錄下巴痘痘</button>
          <button onClick={() => setMessage("最近臉頰刺痛脫皮怎麼辦？")}>臉頰刺痛脫皮</button>
        </div>
      </section>
    </div>
  );
}
