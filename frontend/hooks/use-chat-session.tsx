"use client";
import { useChatGeneration } from "./use-chat-generation";
import { useChatRequestFlow } from "./use-chat-request-flow";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CHAT_FLOW_CONFIG, isChatFlow, type ChatFlow } from "@/lib/chat-flow";
import {
  getChatHistoryState,
  getChatJobStatus,
  createConversation,
  ConversationLimitReachedError,
} from "@/lib/api";
import type { ConversationLimitStatus, QuickReply } from "@/types";
import { resolveCurrentUserId } from "@/lib/auth-client";
import { ChatHistoryPersistence } from "@/lib/chat-history-persistence";
import { canSendChatEntry, claimChatEntry } from "@/lib/chat-entry";
import {
  type ChatMessage,
  getStoredAssistantRoute,
  saveAssistantRoute,
  CHAT_HISTORY_KEY,
  type CachedChatHistory,
  dedupeConsecutiveMessages,
  normalizeInternalActionMessage,
  isVisibleChatMessage,
  mergeServerHistoryWithCachedPresentation,
  inferAssistantRouteFromHistory,
  CHAT_HISTORY_TTL_MS,
  isFaceZoneQuickReplyGroup,
} from "@/lib/chat/message-history";
import {
  getPendingChatKey,
  writePendingChatRequest,
  clearPendingChatRequest,
  readPendingChatRequest,
  CHAT_PENDING_TTL_MS,
} from "@/lib/chat/pending-request";
import { sanitizeRecommendationProducts } from "@/lib/chat/recommendation-evidence";
import {
  sendRootMessageStreamWhenAvailable,
  isConversationBootstrapMessage,
  previewConversationTitle,
  getChatFailureMessage,
} from "@/lib/chat/request-control";
/** Owns conversation lifecycle and exposes UI state/actions to ChatWorkspace. */
export function useChatSession() {
  const searchParams = useSearchParams();
  const router = useRouter();
  /*
   * conversation_id：
   *
   * 同一個 user_id 底下的
   * 某一個獨立對話。
   *
   * 舊網址沒有 conversation_id 時，
   * 使用 default，保留舊資料相容性。
   */
  const newConversationRequested = searchParams.get("new") === "1";
  const conversationId = newConversationRequested
    ? ""
    : (searchParams.get("conversation_id") || "default").trim() || "default";
  const isDraftConversation = searchParams.get("draft") === "1";
  useEffect(() => {
    draftCommittedRef.current = !isDraftConversation;
  }, [conversationId, isDraftConversation]);
  useEffect(() => {
    window.dispatchEvent(
      new CustomEvent("blink-active-conversation", { detail: conversationId }),
    );
  }, [conversationId]);
  /* =======================================================
       Current Flow
    ======================================================= */
  const requestedFlow = useMemo(() => {
    const value = searchParams.get("flow");
    return isChatFlow(value) ? value : null;
  }, [searchParams]);
  const flow: ChatFlow = requestedFlow ?? "skin_consult";
  const config = CHAT_FLOW_CONFIG[flow];
  const [activeAssistantRoute, setActiveAssistantRoute] = useState<string>(
    requestedFlow ?? "clarify",
  );
  useEffect(() => {
    setActiveAssistantRoute(requestedFlow ?? "clarify");
  }, [requestedFlow]);
  /* =======================================================
       Quiz Mode

       mode=start
       → 第一次測驗

       mode=retake
       → 重新測驗
    ======================================================= */
  const quizMode = searchParams.get("mode");
  /* =======================================================
       Greeting
    ======================================================= */
  const initialGreeting =
    flow === "customer_quiz"
      ? quizMode === "retake"
        ? "嗨～我們重新做一次消費人格測驗吧！" +
          "我會一次問你一題，請依照平常購買保養品時最接近你的想法回答就可以了 ♡"
        : "嗨～接下來我們來做個簡單的消費人格測驗吧！" +
          "我會一次問你一題，請依照平常購買保養品時最接近你的想法回答就可以了 ♡"
      : config.greeting;
  const loadingMessage =
    flow === "skin_record"
      ? "BLINK AI 思考中，正在整理你的膚況"
      : "BLINK AI 思考中，正在為你整理需求";
  /* =======================================================
       Chat State
    ======================================================= */
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "initial-greeting",
      role: "assistant",
      content: initialGreeting,
    },
  ]);
  /*
   * 是否已完成聊天歷史讀取。
   *
   * 避免頁面一載入時，
   * initial greeting 把舊紀錄覆蓋掉。
   */
  const [historyLoaded, setHistoryLoaded] = useState(false);
  /*
   * 紀錄目前畫面已完成載入的 conversation_id。
   *
   * 避免切換對話瞬間，
   * 把上一個對話的 messages
   * 寫入新的 sessionStorage key。
   */
  const [loadedConversationId, setLoadedConversationId] = useState("");
  // Include the member id as well as the conversation when authorizing cache writes.
  const [loadedHistoryKey, setLoadedHistoryKey] = useState("");
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const hasVisibleLoadingIndicator = messages.some(
    (message) => message.id === "loading-indicator",
  );
  const isGenerationActive = isLoading || hasVisibleLoadingIndicator;
  const [conversationLimit, setConversationLimit] =
    useState<ConversationLimitStatus | null>(null);
  const conversationBlocked = conversationLimit?.blocked === true;
  const [newConversationError, setNewConversationError] = useState("");
  const conversationInitializing =
    newConversationRequested && !newConversationError;
  const [quickReplySelections, setQuickReplySelections] = useState<
    Record<string, string[]>
  >({});
  /* =======================================================
       Customer Quiz State
    ======================================================= */
  /*
   * 是否顯示 CustomerQuiz。
   *
   * false：
   * 還沒開始 Quiz，
   * 或 Quiz 已經結束並開始下一個對話。
   *
   * true：
   * 正在 Quiz，
   * 或正在查看 Quiz 結果。
   */
  const [showCustomerQuiz, setShowCustomerQuiz] = useState(false);
  /*
   * Quiz 是否已經完整完成：
   *
   * 1. 所有題目作答完成
   * 2. submitQuiz 成功
   * 3. 已經取得消費人格 result
   *
   * 只有這時候，
   * 使用者輸入下一個聊天問題，
   * 才會把 Quiz 收起來。
   */
  const [quizCompleted, setQuizCompleted] = useState(false);
  /* =======================================================
       Chat User

       登入時：
       blink_user_id

       未登入時：
       blink_guest_user_id
    ======================================================= */
  const [userId, setUserId] = useState("");
  useEffect(() => {
    let cancelled = false;
    void resolveCurrentUserId()
      .then((resolvedUserId) => {
        if (!cancelled) setUserId(resolvedUserId);
      })
      .catch(() => console.error("Unable to resolve chat identity"));
    return () => {
      cancelled = true;
    };
  }, []);
  // Keep the confirmed request flow separate from the assistant's display label.
  const { currentRequestFlow, rememberAssistantResponse } = useChatRequestFlow(
    userId,
    conversationId,
    requestedFlow,
    setActiveAssistantRoute,
  );

  const chatHistoryKey = useMemo(
    () => CHAT_HISTORY_KEY + ":" + userId + ":" + conversationId,
    [userId, conversationId],
  );
  const pendingChatKey = useMemo(
    () => getPendingChatKey(chatHistoryKey),
    [chatHistoryKey],
  );
  function beginChatRequest(
    message: string,
    displayMessage?: string,
    clientMessageId?: string,
  ): string | null {
    if (chatRequestInFlightRef.current) {
      return null;
    }
    const requestId = crypto.randomUUID();
    chatRequestInFlightRef.current = true;
    writePendingChatRequest(
      pendingChatKey,
      message,
      displayMessage,
      clientMessageId,
      requestId,
    );
    setIsLoading(true);
    return requestId;
  }
  function finishChatRequest(): void {
    chatRequestInFlightRef.current = false;
    clearPendingChatRequest(pendingChatKey);
    setIsLoading(false);
  }
  const autoSent = useRef(false);
  const newConversationStarted = useRef(false);
  const newConversationInFlight = useRef(false);
  const chatRequestInFlightRef = useRef(false);
  const draftCommittedRef = useRef(false);
  const messageAreaRef = useRef<HTMLDivElement | null>(null);
  const {
    cancelScheduledStreamUpdate,
    scheduleStreamingReply,
    beginGenerationControl,
    finishGenerationControl,
    cancelGeneration,
    isGenerationAbort,
    finalizeCancelledGeneration,
  } = useChatGeneration(setMessages, messageAreaRef, finishChatRequest);

  const historyPersistenceRef =
    useRef<ChatHistoryPersistence<ChatMessage> | null>(null);
  if (historyPersistenceRef.current === null) {
    historyPersistenceRef.current = new ChatHistoryPersistence<ChatMessage>();
  }

  const initialMessage = searchParams.get("message");
  /* =======================================================
       Load Chat History

       GetZep：
       主要來源

       sessionStorage：
       備援來源
    ======================================================= */
  useEffect(() => {
    if (
      !newConversationRequested ||
      !userId ||
      newConversationStarted.current
    ) {
      return;
    }
    newConversationStarted.current = true;
    setNewConversationError("");
    void createConversation(userId)
      .then((conversation) => {
        const params = new URLSearchParams(searchParams.toString());
        params.delete("new");
        params.set("conversation_id", conversation.conversation_id);
        params.set("draft", "1");
        router.replace("/chat?" + params.toString());
      })
      .catch((error) => {
        newConversationStarted.current = false;
        console.error("Create homepage conversation failed:", error);
        setNewConversationError("無法建立新對話，請稍後重試。");
      });
  }, [newConversationRequested, router, searchParams, userId]);
  useEffect(() => {
    let cancelled = false;
    /*
     * conversation_id 改變時，
     * 先停止自動儲存並清空舊畫面。
     */
    setHistoryLoaded(false);
    setConversationLimit(null);
    setLoadedConversationId("");
    setLoadedHistoryKey("");
    setMessages([
      {
        id: "initial-greeting",
        role: "assistant",
        content: initialGreeting,
      },
    ]);
    setInput("");
    setQuickReplySelections({});
    setShowCustomerQuiz(false);
    setQuizCompleted(false);
    autoSent.current = false;
    async function loadHistory() {
      if (!userId || !conversationId || isDraftConversation) {
        setLoadedHistoryKey(chatHistoryKey);
        setLoadedConversationId(conversationId);
        setHistoryLoaded(true);
        return;
      }
      let cachedHistory: ChatMessage[] = [];
      try {
        const saved = sessionStorage.getItem(chatHistoryKey);
        const parsed = saved ? (JSON.parse(saved) as CachedChatHistory) : null;
        if (
          parsed &&
          parsed.version === 1 &&
          Number.isFinite(parsed.expiresAt) &&
          parsed.expiresAt > Date.now() &&
          Array.isArray(parsed.messages)
        ) {
          cachedHistory = dedupeConsecutiveMessages(
            parsed.messages
              .map(normalizeInternalActionMessage)
              .filter(
                (message) =>
                  message.id !== "loading-indicator" &&
                  isVisibleChatMessage(message),
              ),
          );
        } else if (saved) {
          window.sessionStorage.removeItem(chatHistoryKey);
        }
      } catch (error) {
        console.error("Load local chat history failed:", error);
      }
      let restored: ChatMessage[] = [];
      try {
        const historyState = await getChatHistoryState(userId, conversationId);
        setConversationLimit(historyState.conversation_limit);
        const remote = dedupeConsecutiveMessages(
          historyState.messages
            .map(normalizeInternalActionMessage)
            .filter(
              (message) =>
                (message.role === "user" || message.role === "assistant") &&
                isVisibleChatMessage(message),
            ),
        );
        /*
         * The server owns content, order and identity.
         * Local data may only restore presentation fields
         * that the history endpoint does not persist yet.
         */
        restored = mergeServerHistoryWithCachedPresentation(
          remote,
          cachedHistory,
        );
      } catch (error) {
        console.error("Load GetZep history failed:", error);
        /* Offline/network fallback only. */
        restored = cachedHistory;
      }
      if (!cancelled) {
        const restoredRoute =
          getStoredAssistantRoute(userId, conversationId) || requestedFlow;
        currentRequestFlow();
        const inferredRoute =
          restoredRoute || inferAssistantRouteFromHistory(restored);
        setActiveAssistantRoute(inferredRoute || "clarify");
        if (inferredRoute) {
          saveAssistantRoute(userId, conversationId, inferredRoute);
        }
        if (restored.length > 0) {
          /* Existing conversations must be rendered from persisted history only. */
          setMessages(restored);
        }
        setLoadedHistoryKey(chatHistoryKey);
        setLoadedConversationId(conversationId);
        setHistoryLoaded(true);
      }
    }
    void loadHistory();
    return () => {
      cancelled = true;
    };
  }, [
    chatHistoryKey,
    userId,
    conversationId,
    initialGreeting,
    requestedFlow,
    isDraftConversation,
  ]);
  useEffect(() => {
    const pending = readPendingChatRequest(pendingChatKey);
    if (!pending) return;
    let cancelled = false;
    let timer: number | null = null;
    const ensureLoadingIndicator = () => {
      if (cancelled) return;
      setIsLoading(true);
      setMessages((current) => {
        const next = [...current];
        const hasPendingUser = next.some(
          (message) =>
            message.role === "user" &&
            ((pending.clientMessageId &&
              message.id === pending.clientMessageId) ||
              (message.requestContent ?? message.content).trim() ===
                pending.message.trim()),
        );
        if (pending.displayMessage && !hasPendingUser) {
          next.push({
            id: pending.clientMessageId || `pending-user-${pending.startedAt}`,
            role: "user",
            content: pending.displayMessage,
            requestContent: pending.message,
          });
        }
        if (!next.some((message) => message.id === "loading-indicator")) {
          next.push({
            id: "loading-indicator",
            role: "assistant",
            content: loadingMessage,
          });
        }
        return next;
      });
    };
    const stopRestoredLoading = () => {
      if (cancelled) return;
      clearPendingChatRequest(pendingChatKey);
      setIsLoading(false);
      setMessages((current) =>
        current.filter((message) => message.id !== "loading-indicator"),
      );
    };
    let pollDelayMs = 1000;
    let missingJobStartedAt: number | null = null;
    async function pollForCompletedReply() {
      if (cancelled) return;
      if (!pending.requestId) {
        stopRestoredLoading();
        return;
      }
      try {
        const job = await getChatJobStatus(userId, pending.requestId);
        if (job === null) {
          missingJobStartedAt ??= Date.now();
          if (Date.now() - missingJobStartedAt >= 15000) {
            stopRestoredLoading();
            return;
          }
        } else {
          missingJobStartedAt = null;
        }
        if (job?.status === "completed" && job.result && !cancelled) {
          const res = job.result;
          setConversationLimit(res.conversation_limit ?? null);
          rememberAssistantResponse(res);
          clearPendingChatRequest(pendingChatKey);
          setMessages((current) => [
            ...current.filter((message) => message.id !== "loading-indicator"),
            {
              id: crypto.randomUUID(),
              role: "assistant",
              content: res.reply,
              products: sanitizeRecommendationProducts(res.products),
              created_at: new Date().toISOString(),
              quickReplies: res.cards?.length ? [] : (res.quick_replies ?? []),
              cards: res.cards ?? [],
            },
          ]);
          setLoadedConversationId(conversationId);
          setHistoryLoaded(true);
          setIsLoading(false);
          window.dispatchEvent(
            new CustomEvent("blink-conversations-updated", {
              detail: { conversationId },
            }),
          );
          return;
        }
        if (job?.status === "failed" && !cancelled) {
          stopRestoredLoading();
          setMessages((current) => [
            ...current,
            {
              id: crypto.randomUUID(),
              role: "assistant",
              content: job.error || "這次回覆未完成，請再試一次。",
              created_at: new Date().toISOString(),
            },
          ]);
          return;
        }
      } catch (error) {
        console.error("Poll pending chat status failed:", error);
      }
      if (Date.now() - pending.startedAt >= CHAT_PENDING_TTL_MS) {
        stopRestoredLoading();
        return;
      }
      ensureLoadingIndicator();
      timer = window.setTimeout(pollForCompletedReply, pollDelayMs);
      pollDelayMs = Math.min(Math.round(pollDelayMs * 1.6), 5000);
    }
    ensureLoadingIndicator();
    void pollForCompletedReply();
    return () => {
      cancelled = true;
      if (timer !== null) {
        window.clearTimeout(timer);
      }
    };
  }, [conversationId, loadingMessage, pendingChatKey, requestedFlow, userId]);
  useEffect(() => {
    if (
      !historyLoaded ||
      loadedConversationId !== conversationId ||
      !messageAreaRef.current
    ) {
      return;
    }
    const scrollToLatest = () => {
      const area = messageAreaRef.current;
      if (area) area.scrollTop = area.scrollHeight;
    };
    const frame = window.requestAnimationFrame(scrollToLatest);
    const shortDelay = window.setTimeout(scrollToLatest, 120);
    const layoutDelay = window.setTimeout(scrollToLatest, 450);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(shortDelay);
      window.clearTimeout(layoutDelay);
    };
  }, [conversationId, historyLoaded, loadedConversationId, messages.length]);
  /* =======================================================
       Save Chat History

       已完成的 messages 改變時保存；
       串流占位訊息更新不重寫相同的歷史。
    ======================================================= */
  useEffect(() => {
    /*
     * 第一次聊天歷史還沒讀完之前，
     * 絕對不要寫入。
     *
     * 否則 initial greeting
     * 可能覆蓋原本聊天。
     */
    if (
      !historyLoaded ||
      !userId ||
      loadedHistoryKey !== chatHistoryKey ||
      loadedConversationId !== conversationId
    ) {
      return;
    }
    try {
      const messagesToSave = messages.filter(
        (message) =>
          message.id !== "loading-indicator" && isVisibleChatMessage(message),
      );
      historyPersistenceRef.current!.persist(
        sessionStorage,
        chatHistoryKey,
        messagesToSave,
        Date.now() + CHAT_HISTORY_TTL_MS,
      );
    } catch (error) {
      console.error("Save chat history failed:", error);
    }
  }, [
    messages,
    historyLoaded,
    chatHistoryKey,
    userId,
    conversationId,
    loadedConversationId,
    loadedHistoryKey,
  ]);
  /* =======================================================
       Send Normal Message

       一般聊天：
       → sendRootMessage()
       → Root Agent
    ======================================================= */
  async function sendMessage(text: string, showUserMessage = true) {
    if (conversationBlocked) {
      return;
    }
    const clientMessageId = showUserMessage ? crypto.randomUUID() : undefined;
    const requestId = beginChatRequest(
      text,
      showUserMessage ? text : undefined,
      clientMessageId,
    );
    if (!requestId) {
      return;
    }
    setMessages((current) => {
      const next = showUserMessage
        ? [...current]
        : current.filter((message) => message.id !== "initial-greeting");
      if (showUserMessage) {
        next.push({
          id: clientMessageId!,
          role: "user",
          content: text,
          requestContent: text,
          created_at: new Date().toISOString(),
        });
      }
      next.push({
        id: "loading-indicator",
        role: "assistant",
        content: loadingMessage,
      });
      return next;
    });
    const generationController = beginGenerationControl();
    try {
      let streamedReply = "";
      const res = await sendRootMessageStreamWhenAvailable(
        {
          message: text,
          userId,
          conversationId,
          requestId,
          flow: currentRequestFlow(),
          signal: generationController.signal,
        },
        (delta) => {
          streamedReply += delta;
          scheduleStreamingReply(streamedReply);
        },
      );
      cancelScheduledStreamUpdate();
      setConversationLimit(res.conversation_limit ?? null);
      if (
        isDraftConversation &&
        !draftCommittedRef.current &&
        !isConversationBootstrapMessage(text)
      ) {
        draftCommittedRef.current = true;
        const params = new URLSearchParams(searchParams.toString());
        params.delete("draft");
        params.delete("new");
        params.delete("message");
        window.history.replaceState(null, "", "/chat?" + params.toString());
        window.dispatchEvent(
          new CustomEvent("blink-conversations-updated", {
            detail: {
              conversationId,
              title: previewConversationTitle(text, requestedFlow),
            },
          }),
        );
      }
      rememberAssistantResponse(res);
      setMessages((current) => [
        ...current.filter((message) => message.id !== "loading-indicator"),
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: res.reply,
          products: sanitizeRecommendationProducts(res.products),
          created_at: new Date().toISOString(),
          quickReplies: res.cards?.length ? [] : (res.quick_replies ?? []),
          cards: res.cards ?? [],
        },
      ]);
    } catch (error) {
      if (isGenerationAbort(error, generationController)) {
        finalizeCancelledGeneration();
        return;
      }
      if (error instanceof ConversationLimitReachedError) {
        setConversationLimit(error.limit);
        setMessages((current) =>
          current.filter(
            (message) =>
              message.id !== "loading-indicator" &&
              message.id !== clientMessageId,
          ),
        );
        return;
      }
      const failureMessage = getChatFailureMessage(error);
      console.warn("Send message rejected:", failureMessage);
      setMessages((current) => [
        ...current.filter((message) => message.id !== "loading-indicator"),
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: failureMessage,
        },
      ]);
    } finally {
      cancelScheduledStreamUpdate();
      finishGenerationControl(generationController);
      finishChatRequest();
    }
  }
  /* =======================================================
       Quick Reply
    ======================================================= */
  async function sendQuickReply(
    value: string,
    displayMessage: string,
    clientMessageId: string,
    action?: string,
  ) {
    if (conversationBlocked) {
      return;
    }
    const requestId = beginChatRequest(value, displayMessage, clientMessageId);
    if (!requestId) {
      return;
    }
    setMessages((current) => [
      ...current,
      {
        id: clientMessageId,
        role: "user",
        content: displayMessage,
        requestContent: value,
        created_at: new Date().toISOString(),
      },
      {
        id: "loading-indicator",
        role: "assistant",
        content: loadingMessage,
      },
    ]);
    const generationController = beginGenerationControl();
    try {
      let streamedReply = "";
      const res = await sendRootMessageStreamWhenAvailable(
        {
          message: value,
          userId,
          conversationId,
          requestId,
          flow: currentRequestFlow(),
          action,
          signal: generationController.signal,
        },
        (delta) => {
          streamedReply += delta;
          scheduleStreamingReply(streamedReply);
        },
      );
      cancelScheduledStreamUpdate();
      setConversationLimit(res.conversation_limit ?? null);
      if (
        isDraftConversation &&
        !draftCommittedRef.current &&
        !isConversationBootstrapMessage(value)
      ) {
        draftCommittedRef.current = true;
        const params = new URLSearchParams(searchParams.toString());
        params.delete("draft");
        params.delete("new");
        params.delete("message");
        window.history.replaceState(null, "", "/chat?" + params.toString());
        window.dispatchEvent(
          new CustomEvent("blink-conversations-updated", {
            detail: {
              conversationId,
              title: previewConversationTitle(displayMessage, requestedFlow),
            },
          }),
        );
      }
      rememberAssistantResponse(res);
      setMessages((current) => [
        ...current.filter((message) => message.id !== "loading-indicator"),
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: res.reply,
          products: sanitizeRecommendationProducts(res.products),
          created_at: new Date().toISOString(),
          quickReplies: res.cards?.length ? [] : (res.quick_replies ?? []),
          cards: res.cards ?? [],
        },
      ]);
    } catch (error) {
      if (isGenerationAbort(error, generationController)) {
        finalizeCancelledGeneration();
        return;
      }
      if (error instanceof ConversationLimitReachedError) {
        setConversationLimit(error.limit);
        setMessages((current) =>
          current.filter(
            (message) =>
              message.id !== "loading-indicator" &&
              message.id !== clientMessageId,
          ),
        );
        return;
      }
      const failureMessage = getChatFailureMessage(error);
      console.warn("Quick reply rejected:", failureMessage);
      setMessages((current) => [
        ...current.filter((message) => message.id !== "loading-indicator"),
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: failureMessage,
        },
      ]);
    } finally {
      cancelScheduledStreamUpdate();
      finishGenerationControl(generationController);
      finishChatRequest();
    }
  }
  /* =======================================================
       Option
    ======================================================= */
  function handleRegenerate(): void {
    if (isLoading || conversationBlocked) {
      return;
    }
    const lastUserIndex = messages.findLastIndex(
      (message) => message.role === "user",
    );
    if (lastUserIndex < 0) {
      return;
    }
    const lastUserMessage = messages[lastUserIndex];
    const requestText = (
      lastUserMessage.requestContent ?? lastUserMessage.content
    ).trim();
    if (!requestText) {
      return;
    }
    setMessages((current) => current.slice(0, lastUserIndex + 1));
    void sendMessage(requestText, false);
  }
  function handleOption(label: string, value: string, action?: string) {
    if (isLoading || conversationBlocked) {
      return;
    }
    const opensSkinReport =
      value === "open_skin_report" ||
      value === "我要看膚況分析表" ||
      value === "我要看膚況分析報告";
    if (opensSkinReport) {
      router.push("/skin-report");
      return;
    }
    const clientMessageId = crypto.randomUUID();
    void sendQuickReply(value, label, clientMessageId, action);
  }
  function toggleQuickReplySelection(messageId: string, value: string) {
    if (isLoading) {
      return;
    }
    setQuickReplySelections((current) => {
      const selected = current[messageId] ?? [];
      const next = selected.includes(value)
        ? selected.filter((item) => item !== value)
        : [...selected, value];
      return {
        ...current,
        [messageId]: next,
      };
    });
  }
  function submitQuickReplySelection(
    messageId: string,
    quickReplies: QuickReply[],
  ) {
    const selectedValues = quickReplySelections[messageId] ?? [];
    const selectedReplies = quickReplies.filter((quickReply) =>
      selectedValues.includes(quickReply.value),
    );
    if (isLoading || selectedReplies.length === 0) {
      return;
    }
    setQuickReplySelections((current) => {
      const next = {
        ...current,
      };
      delete next[messageId];
      return next;
    });
    handleOption(
      selectedReplies.map((quickReply) => quickReply.label).join("、"),
      selectedReplies.map((quickReply) => quickReply.value).join("、"),
      isFaceZoneQuickReplyGroup(quickReplies) ? "record_location" : undefined,
    );
  }
  /* =======================================================
       End Chat

       只有按「結束對話」才會：

       1. 清除後端 session
       2. 清除 sessionStorage 對話
       3. 清除畫面 messages
       4. 關閉 Quiz
    ======================================================= */
  async function handleEndChat() {
    if (!userId || isLoading || newConversationInFlight.current) {
      return;
    }
    newConversationInFlight.current = true;
    setNewConversationError("");
    setIsLoading(true);
    try {
      /*
       * 建立新的 conversation_id。
       *
       * 舊 conversation 不刪除，
       * 因此仍會保留在側邊欄。
       */
      const conversation = await createConversation(userId);
      setConversationLimit(null);
      const params = new URLSearchParams();
      params.set("flow", flow);
      params.set("conversation_id", conversation.conversation_id);
      params.set("draft", "1");
      if (quizMode) {
        params.set("mode", quizMode);
      }
      /*
       * 通知 AppShell：
       * 對話清單需要重新整理。
       */
      window.dispatchEvent(new Event("blink-conversations-updated"));
      router.push(`/chat?${params.toString()}`);
    } catch (error) {
      console.error("Create conversation failed:", error);
      setNewConversationError("無法建立新對話，請稍後重試。");
    } finally {
      newConversationInFlight.current = false;
      setIsLoading(false);
    }
  }
  /* =======================================================
       Flow / Mode 改變

       不清除歷史 messages。

       但：

       - 關閉目前 Quiz UI
       - 清除 Quiz completed state
       - 清空輸入框
    ======================================================= */
  useEffect(() => {
    if (!historyLoaded || newConversationRequested || !conversationId) {
      return;
    }
    setInput("");
    setShowCustomerQuiz(false);
    setQuizCompleted(false);
    autoSent.current = false;
  }, [flow, quizMode, historyLoaded]);
  useEffect(() => {
    if (
      !historyLoaded ||
      flow !== "customer_quiz" ||
      !userId ||
      newConversationRequested ||
      !conversationId ||
      loadedConversationId !== conversationId ||
      loadedHistoryKey !== chatHistoryKey
    )
      return;
    // Completed attempts have no draft. Mount the quiz so it can restore the
    // member's saved result (or the guest's session result) without resubmitting.
    setShowCustomerQuiz(true);
    setQuizCompleted(false);
  }, [
    flow,
    quizMode,
    historyLoaded,
    userId,
    newConversationRequested,
    conversationId,
    loadedConversationId,
    loadedHistoryKey,
    chatHistoryKey,
  ]);
  /* =======================================================
       Initial Message

       skin_record：
       保留原本自動進場。

       customer_quiz：
       不會自動送 Root。
    ======================================================= */
  useEffect(() => {
    /*
     * 必須先完成聊天歷史讀取。
     */
    if (
      !canSendChatEntry({
        userId,
        conversationId,
        historyLoaded,
        loadedConversationId,
        loadedHistoryKey,
        chatHistoryKey,
        newConversationRequested,
        generationActive: isGenerationActive,
      })
    ) {
      return;
    }
    /*
     * Customer Quiz 完全由前端 Quiz UI 處理。
     */
    if (flow === "customer_quiz") {
      return;
    }
    const entryMessage =
      initialMessage ?? (flow === "skin_record" ? "cycle_skin_tracking" : null);
    const isAutomaticSkinRecordStart = entryMessage === "cycle_skin_tracking";
    if (isAutomaticSkinRecordStart && !isDraftConversation) {
      return;
    }
    if (
      entryMessage &&
      !autoSent.current &&
      messages.length === 1 &&
      messages[0]?.id === "initial-greeting"
    ) {
      autoSent.current = true;
      if (!claimChatEntry(sessionStorage, userId, conversationId, entryMessage))
        return;
      const params = new URLSearchParams(searchParams.toString());
      params.delete("message");
      window.history.replaceState(null, "", "/chat?" + params.toString());
      void sendMessage(entryMessage, entryMessage !== "cycle_skin_tracking");
    }
  }, [
    flow,
    initialMessage,
    isDraftConversation,
    historyLoaded,
    userId,
    loadedConversationId,
    loadedHistoryKey,
    chatHistoryKey,
    isGenerationActive,
    messages,
    newConversationRequested,
    conversationId,
  ]);
  /* =======================================================
       Submit
    ======================================================= */
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = input.trim();
    if (
      !trimmed ||
      isLoading ||
      conversationInitializing ||
      conversationBlocked
    ) {
      return;
    }
    setInput("");
    /* =====================================================
           Customer Quiz - 第一次進入

           使用者從 Profile：

           開始測驗
           或
           重新測驗

           進入 customer_quiz。

           第一個文字輸入只當作：

           「我要開始測驗」

           不送 Root Agent。
        ===================================================== */
    if (flow === "customer_quiz" && !showCustomerQuiz) {
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "user",
          content: trimmed,
        },
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: "好～那我們開始吧 ♡",
        },
      ]);
      setShowCustomerQuiz(true);
      setQuizCompleted(false);
      return;
    }
    /* =====================================================
           Customer Quiz 已完成

           情況：

           使用者已經：

           1. 完成 Quiz
           2. 看完人格分析結果

           接著在下面輸入新的問題：

           「請推薦乾肌適合的產品給我」

           代表他已經開始下一段一般聊天。

           此時：

           1. CustomerQuiz 收起
           2. Quiz 結果仍然已存在 MongoDB
           3. 舊聊天紀錄不刪除
           4. 新問題正常送 Root Agent
        ===================================================== */
    if (flow === "customer_quiz" && showCustomerQuiz && quizCompleted) {
      setShowCustomerQuiz(false);
      setQuizCompleted(false);
      void sendMessage(trimmed);
      return;
    }
    /* =====================================================
           Normal Chat

           其他 flow：
           正常送 Root Agent。

           Quiz 尚未完成時，
           如果使用者仍然輸入文字，
           也維持你目前原本的行為。
        ===================================================== */
    void sendMessage(trimmed);
  }
  return {
    config,
    activeAssistantRoute,
    isLoading,
    handleEndChat,
    newConversationError,
    messageAreaRef,
    messages,
    flow,
    newConversationRequested,
    isDraftConversation,
    autoSent,
    handleRegenerate,
    isGenerationActive,
    conversationBlocked,
    cancelGeneration,
    handleOption,
    sendQuickReply,
    quickReplySelections,
    toggleQuickReplySelection,
    submitQuickReplySelection,
    showCustomerQuiz,
    setQuizCompleted,
    handleSubmit,
    input,
    setInput,
    conversationInitializing,
  };
}
