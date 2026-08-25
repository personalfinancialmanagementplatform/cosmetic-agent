"use client";

import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/Icon";
import { PageHeader } from "@/components/PageHeader";
import {
  sendSkinTrackingMessage,
  SkinTrackingApiError
} from "@/lib/skin-tracking-api";
import type { SkinTrackingQuickReply } from "@/types/skin-tracking";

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
  if (!(error instanceof SkinTrackingApiError)) return "目前無法連線，請稍後再試一次。";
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
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);

  function appendMessage(role: ConversationItem["role"], text: string) {
    nextMessageId.current += 1;
    setMessages((current) => [
      ...current,
      { id: nextMessageId.current, role, text }
    ]);
  }

  async function sendMessage(message: string, activeSessionId = sessionId) {
    const cleanMessage = message.trim();
    if (!cleanMessage || !activeSessionId || loading) return;

    appendMessage("user", cleanMessage);
    setInput("");
    setQuickReplies([]);
    setDone(false);
    setLoading(true);
    try {
      const response = await sendSkinTrackingMessage({
        message: cleanMessage,
        sessionId: activeSessionId
      });
      appendMessage("assistant", response.reply);
      setQuickReplies(response.quick_replies);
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
    void sendMessage(initialMessage, activeSessionId);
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
