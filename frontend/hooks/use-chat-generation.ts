"use client";
import {
  useRef,
  useEffect,
  type Dispatch,
  type SetStateAction,
  type RefObject,
} from "react";
import type { ChatMessage } from "@/lib/chat/message-history";
export function useChatGeneration(
  setMessages: Dispatch<SetStateAction<ChatMessage[]>>,
  messageAreaRef: RefObject<HTMLDivElement>,
  finishChatRequest: () => void,
) {
  const activeGenerationControllerRef = useRef<AbortController | null>(null);
  const streamUpdateFrameRef = useRef<number | null>(null);
  const pendingStreamContentRef = useRef("");
  function cancelScheduledStreamUpdate(): void {
    if (streamUpdateFrameRef.current !== null) {
      window.cancelAnimationFrame(streamUpdateFrameRef.current);
      streamUpdateFrameRef.current = null;
    }
    pendingStreamContentRef.current = "";
  }
  function scheduleStreamingReply(content: string): void {
    pendingStreamContentRef.current = content;
    if (streamUpdateFrameRef.current !== null) {
      return;
    }
    streamUpdateFrameRef.current = window.requestAnimationFrame(() => {
      streamUpdateFrameRef.current = null;
      const nextContent = pendingStreamContentRef.current;
      setMessages((current) =>
        current.map((message) =>
          message.id === "loading-indicator"
            ? {
                ...message,
                content: nextContent,
                created_at: message.created_at ?? new Date().toISOString(),
              }
            : message,
        ),
      );
      window.requestAnimationFrame(() => {
        const area = messageAreaRef.current;
        if (area) {
          area.scrollTop = area.scrollHeight;
        }
      });
    });
  }
  function beginGenerationControl(): AbortController {
    const controller = new AbortController();
    activeGenerationControllerRef.current = controller;
    return controller;
  }
  function finishGenerationControl(controller: AbortController): void {
    if (activeGenerationControllerRef.current !== controller) {
      return;
    }
    activeGenerationControllerRef.current = null;
  }
  function cancelGeneration(): void {
    const controller = activeGenerationControllerRef.current;
    if (!controller) {
      finalizeCancelledGeneration();
      finishChatRequest();
      return;
    }
    controller.abort();
  }
  function isGenerationAbort(
    error: unknown,
    controller: AbortController,
  ): boolean {
    return (
      controller.signal.aborted ||
      (error instanceof DOMException && error.name === "AbortError")
    );
  }
  function finalizeCancelledGeneration(): void {
    setMessages((current) =>
      current.flatMap((message) => {
        if (message.id !== "loading-indicator") {
          return [message];
        }
        const partialContent = message.content.trim();
        if (!partialContent) {
          return [];
        }
        return [
          {
            ...message,
            id: crypto.randomUUID(),
            content: partialContent + "\n\n（已取消生成）",
            created_at: new Date().toISOString(),
          },
        ];
      }),
    );
  }
  useEffect(() => () => cancelScheduledStreamUpdate(), []);
  return {
    cancelScheduledStreamUpdate,
    scheduleStreamingReply,
    beginGenerationControl,
    finishGenerationControl,
    cancelGeneration,
    isGenerationAbort,
    finalizeCancelledGeneration,
  };
}
