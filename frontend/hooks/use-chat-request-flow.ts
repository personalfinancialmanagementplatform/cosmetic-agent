"use client";
import { useRef, type Dispatch, type SetStateAction } from "react";
import type { ChatFlow } from "@/lib/chat-flow";
import {
  nextChatRequestFlow,
  restoreChatRequestFlow,
  type ChatRequestFlow,
} from "@/lib/chat-request-flow";
import {
  getAssistantRouteStorageKey,
  getStoredAssistantRoute,
  saveAssistantRoute,
} from "@/lib/chat/message-history";
export function useChatRequestFlow(
  userId: string,
  conversationId: string,
  requestedFlow: ChatFlow | null,
  setActiveAssistantRoute: Dispatch<SetStateAction<string>>,
) {
  const confirmedRequestFlow = useRef<{
    key: string;
    flow: ChatRequestFlow | undefined;
  } | null>(null);
  function currentRequestFlow(): ChatRequestFlow | undefined {
    const key =
      getAssistantRouteStorageKey(userId, conversationId) + ":request-flow";
    if (confirmedRequestFlow.current?.key === key)
      return confirmedRequestFlow.current.flow;
    let savedFlow: string | null = null;
    let savedRoute = "";
    try {
      savedFlow = sessionStorage.getItem(key);
      savedRoute = getStoredAssistantRoute(userId, conversationId);
    } catch {
      /* Continue with the URL seed if browser storage is unavailable. */
    }
    const nextFlow = restoreChatRequestFlow(
      requestedFlow,
      savedFlow,
      savedRoute,
    );
    confirmedRequestFlow.current = { key, flow: nextFlow };
    return nextFlow;
  }
  function rememberAssistantResponse(response: {
    route?: string;
    next_flow?: string;
  }): void {
    const nextFlow = nextChatRequestFlow(currentRequestFlow(), response);
    const key =
      getAssistantRouteStorageKey(userId, conversationId) + ":request-flow";
    confirmedRequestFlow.current = { key, flow: nextFlow };
    if (response.route) setActiveAssistantRoute(response.route);
    try {
      if (nextFlow) sessionStorage.setItem(key, nextFlow);
      if (response.route)
        saveAssistantRoute(userId, conversationId, response.route);
    } catch {
      /* The in-memory flow remains authoritative for this conversation. */
    }
  }
  return { currentRequestFlow, rememberAssistantResponse };
}
