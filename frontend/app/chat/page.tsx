"use client";

import "./compact-chat.css";
import { Suspense } from "react";
import { ChatWorkspace } from "@/components/chat/ChatWorkspace";

export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <main className="pure-chat-page">
          <section className="retro-chat-panel">
            <div className="chat-message-area">BLINK AI 聊天載入中…</div>
          </section>
        </main>
      }
    >
      <ChatWorkspace />
    </Suspense>
  );
}
