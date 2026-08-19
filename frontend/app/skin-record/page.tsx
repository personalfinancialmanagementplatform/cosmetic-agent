"use client";

import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/Icon";
import { PageHeader } from "@/components/PageHeader";
import { ApiRequestError, sendSkinTrackingMessage } from "@/lib/api";
import type { SkinTrackingCard, SkinTrackingQuickReply } from "@/types";

type ConversationItem = {
  id: number;
  role: "user" | "assistant";
  text: string;
};

function makeSessionId(): string {
  if (typeof window !== "undefined" && window.crypto?.randomUUID) {
    return `skin-${window.crypto.randomUUID()}`;
  }
  return `skin-${Date.now().toString(36)}`;
}

function browserErrorMessage(error: unknown): string {
  if (!(error instanceof ApiRequestError)) return "目前無法連線，請稍後再試一次。";
  if (error.status === 410) return "這次對話已過期，請重新開始記錄。";
  if (error.status === 422) return "輸入內容無法處理，請換個方式描述。";
  if (error.status === 503) return "膚況分析服務暫時忙碌，請稍後再試。";
  return "目前無法完成膚況紀錄，請稍後再試一次。";
}

export default function SkinRecordPage() {
  const started = useRef(false);
  const nextMessageId = useRef(0);
  const [sessionId, setSessionId] = useState("");
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ConversationItem[]>([]);
  const [quickReplies, setQuickReplies] = useState<SkinTrackingQuickReply[]>([]);
  const [cards, setCards] = useState<SkinTrackingCard[]>([]);
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);

  function appendMessage(role: ConversationItem["role"], text: string) {
    nextMessageId.current += 1;
    setMessages((current) => [
      ...current,
      { id: nextMessageId.current, role, text }
    ]);
  }

  async function sendMessage(
    message: string,
    activeSessionId = sessionId,
    showUserMessage = true
  ) {
    const cleanMessage = message.trim();
    if (!cleanMessage || !activeSessionId || loading) return;

    if (showUserMessage) appendMessage("user", cleanMessage);
    setInput("");
    setQuickReplies([]);
    setCards([]);
    setDone(false);
    setLoading(true);
    try {
      const response = await sendSkinTrackingMessage({
        message: cleanMessage,
        sessionId: activeSessionId
      });
      const responseCards = response.cards ?? [];
      appendMessage("assistant", response.reply);
      setCards(responseCards);
      setQuickReplies(responseCards.length > 0 ? [] : response.quick_replies);
      setDone(response.done);
    } catch (error) {
      appendMessage("assistant", browserErrorMessage(error));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    // React development mode can run effects twice; one URL message must start one turn.
    if (started.current) return;
    started.current = true;

    const params = new URLSearchParams(window.location.search);
    const activeSessionId = params.get("session_id")?.trim() || makeSessionId();
    const initialMessage = params.get("message")?.trim() || "開始記錄膚況";
    setSessionId(activeSessionId);

    // Remove the initial message after consuming it so a page reload does not resend it.
    params.delete("message");
    params.set("session_id", activeSessionId);
    window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}`);
    void sendMessage(initialMessage, activeSessionId, initialMessage !== "cycle_skin_tracking");
  }, []);

  return (
    <div className="content-wrap record-page">
      <PageHeader
        eyebrow="TODAY'S SKIN"
        title="膚況紀錄"
        description="直接描述今天的狀況，我會逐步確認部位、程度與時間。"
      />

      <section className="composer-panel retro-frame" aria-live="polite">
        <span className="composer-label">SKIN TRACKING</span>

        {messages.map((message) => (
          <div className="clarify-bubble" key={message.id}>
            <strong>{message.role === "assistant" ? "BLINK AI" : "你"}</strong>
            <p>{message.text}</p>
          </div>
        ))}

        {loading ? <p className="inline-notice">正在整理你的描述…</p> : null}
        {done ? <p className="inline-notice">這輪紀錄已完成，你也可以繼續描述新的膚況。</p> : null}

        {cards.length > 0 ? (
          <div className="tracking-card-stack" aria-label="膚況互動字卡">
            {cards.map((card, cardIndex) => (
              <section
                className={`tracking-card tracking-card-${card.type}`}
                key={`${card.type}-${card.title}-${cardIndex}`}
              >
                <span className="tracking-card-kicker">
                  {card.type === "choice" ? "CHOOSE" : "REVIEW"}
                </span>
                <h3>{card.title}</h3>

                {card.type === "choice" ? (
                  <div className="tracking-card-options">
                    {card.options.map((option) => (
                      <button
                        type="button"
                        key={`${option.label}-${option.value}`}
                        disabled={loading}
                        onClick={() => void sendMessage(option.value)}
                      >
                        {option.label}
                      </button>
                    ))}
                  </div>
                ) : (
                  <>
                    <dl className="tracking-summary-fields">
                      {card.fields.map((field) => (
                        <div key={`${field.label}-${field.value}`}>
                          <dt>{field.label}</dt>
                          <dd>{field.value}</dd>
                        </div>
                      ))}
                    </dl>
                    <div className="tracking-card-actions">
                      {card.actions.map((action) => (
                        <button
                          type="button"
                          className={action.value === "確認" ? "is-primary" : ""}
                          key={`${action.label}-${action.value}`}
                          disabled={loading}
                          onClick={() => void sendMessage(action.value)}
                        >
                          {action.label}
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </section>
            ))}
          </div>
        ) : null}

        {quickReplies.length > 0 ? (
          <div className="prompt-examples" aria-label="快速回覆">
            {quickReplies.map((reply) => (
              <button
                type="button"
                key={`${reply.label}-${reply.value}`}
                disabled={loading}
                onClick={() => void sendMessage(reply.value)}
              >
                {reply.label}
              </button>
            ))}
          </div>
        ) : null}

        <div className="composer-row">
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                void sendMessage(input);
              }
            }}
            placeholder="例如：今天左臉頰有點泛紅，持續兩天了"
            aria-label="描述今天的膚況"
            maxLength={2000}
          />
          <button
            type="button"
            onClick={() => void sendMessage(input)}
            disabled={loading || !input.trim() || !sessionId}
            aria-label="送出膚況描述"
          >
            {loading ? <span className="loading-dot">•••</span> : <Icon name="send" />}
          </button>
        </div>
      </section>
    </div>
  );
}
