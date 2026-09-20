"use client";

import {
  FormEvent,
  Suspense,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import {
  useRouter,
  useSearchParams,
} from "next/navigation";

import {
  CHAT_FLOW_CONFIG,
  isChatFlow,
  type ChatFlow,
} from "@/lib/chat-flow";

import {
  sendRootMessage,
  clearSession,
  getChatHistory,
  createConversation,
  classifyLocally,
} from "@/lib/api";

import type {
  ChatCard,
  QuickReply,
} from "@/types";

import {
  readSession,
} from "@/lib/storage";
import { resolveCurrentUserId } from "@/lib/auth-client";

import CustomerQuiz from "@/components/CustomerQuiz";


/* =========================================================
   User ID
========================================================= */


const CHAT_PENDING_KEY_PREFIX =
  "blink_chat_pending_v1";
const CHAT_PENDING_TTL_MS =
  5 * 60 * 1000;

type PendingChatRequest = {
  message: string;
  displayMessage?: string;
  clientMessageId?: string;
  startedAt: number;
};

function getPendingChatKey(
  chatHistoryKey: string,
): string {
  return (
    CHAT_PENDING_KEY_PREFIX +
    ":" +
    chatHistoryKey
  );
}

function readPendingChatRequest(
  key: string,
): PendingChatRequest | null {
  if (typeof window === "undefined") {
    return null;
  }

  try {
    const raw =
      window.sessionStorage.getItem(key);
    if (!raw) return null;

    const parsed = JSON.parse(
      raw,
    ) as Partial<PendingChatRequest>;
    if (
      typeof parsed.message !== "string" ||
      typeof parsed.startedAt !== "number" ||
      Date.now() - parsed.startedAt >
        CHAT_PENDING_TTL_MS
    ) {
      window.sessionStorage.removeItem(key);
      return null;
    }

    return {
      message: parsed.message,
      displayMessage:
        typeof parsed.displayMessage === "string"
          ? parsed.displayMessage
          : undefined,
      clientMessageId:
        typeof parsed.clientMessageId === "string"
          ? parsed.clientMessageId
          : undefined,
      startedAt: parsed.startedAt,
    };
  } catch {
    window.sessionStorage.removeItem(key);
    return null;
  }
}

function writePendingChatRequest(
  key: string,
  message: string,
  displayMessage?: string,
  clientMessageId?: string,
): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(
    key,
    JSON.stringify({
      message,
      displayMessage,
      clientMessageId,
      startedAt: Date.now(),
    } satisfies PendingChatRequest),
  );
}

function clearPendingChatRequest(
  key: string,
): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(key);
}



/* =========================================================
   Chat Message
========================================================= */

interface ChatMessage {
  id: string;
  created_at?: string;

  role:
    | "assistant"
    | "user";

  content: string;

  /* Friendly label shown for a backend quick-reply value. */
  requestContent?: string;

  quickReplies?: QuickReply[];

  cards?: ChatCard[];
}


/* =========================================================
   Internal Commands

   這些值是前後端控制流程使用的指令，不是真正的使用者訊息。
   不顯示成對話泡泡，也不寫入 sessionStorage。
========================================================= */

const INTERNAL_USER_MESSAGES =
  new Set([
    "cycle_skin_tracking",
  ]);

const SKIN_RECORD_ENTRY_PROMPT =
  "嗨～一起看看今天的肌膚在說什麼吧 ♡ 最近有哪個變化讓你特別在意？你可以直接說完整一點，例如「這兩天下巴冒了幾顆痘，摸起來有點痛」。";


function isVisibleChatMessage(
  message: ChatMessage,
): boolean {
  return !(
    message.role === "user" &&
    INTERNAL_USER_MESSAGES.has(
      message.content.trim(),
    )
  );
}


function dedupeConsecutiveMessages(
  messages: ChatMessage[],
): ChatMessage[] {
  const seenMessageIds =
    new Set<string>();
  let skinRecordEntrySeen =
    false;

  return messages.reduce<ChatMessage[]>(
    (result, originalMessage, index) => {
      const providedId =
        typeof originalMessage.id === "string"
          ? originalMessage.id.trim()
          : "";
      const messageId =
        providedId ||
        [
          "history",
          originalMessage.role,
          index,
        ].join("-");
      const message = {
        ...originalMessage,
        id: messageId,
      };

      if (seenMessageIds.has(messageId)) {
        return result;
      }

      if (
        message.role ===
          "assistant" &&
        message.content.trim() ===
          SKIN_RECORD_ENTRY_PROMPT
      ) {
        if (skinRecordEntrySeen) {
          return result;
        }

        skinRecordEntrySeen = true;
      }

      seenMessageIds.add(messageId);
      result.push(message);
      return result;
    },
    [],
  );
}


function mergeServerHistoryWithCachedPresentation(
  serverHistory: ChatMessage[],
  cachedHistory: ChatMessage[],
): ChatMessage[] {
  const usedCachedIndexes =
    new Set<number>();

  return serverHistory.map(
    (serverMessage) => {
      const cachedIndex =
        cachedHistory.findIndex(
          (cachedMessage, index) => {
            if (
              usedCachedIndexes.has(index) ||
              cachedMessage.role !==
                serverMessage.role
            ) {
              return false;
            }

            if (
              cachedMessage.id ===
              serverMessage.id
            ) {
              return true;
            }

            const cachedCanonicalContent =
              cachedMessage.role === "user"
                ? (
                    cachedMessage.requestContent ??
                    cachedMessage.content
                  )
                : cachedMessage.content;

            return (
              cachedCanonicalContent.trim() ===
              serverMessage.content.trim()
            );
          },
        );

      if (cachedIndex < 0) {
        return serverMessage;
      }

      usedCachedIndexes.add(cachedIndex);
      const cachedMessage =
        cachedHistory[cachedIndex];
      const canRestoreUserLabel =
        serverMessage.role === "user" &&
        cachedMessage.requestContent?.trim() ===
          serverMessage.content.trim();

      return {
        ...serverMessage,
        created_at: serverMessage.created_at || cachedMessage.created_at,
        content: canRestoreUserLabel
          ? cachedMessage.content
          : serverMessage.content,
        requestContent:
          cachedMessage.requestContent,
        quickReplies:
          serverMessage.quickReplies !== undefined
            ? serverMessage.quickReplies
            : cachedMessage.quickReplies,
        cards:
          serverMessage.cards !== undefined
            ? serverMessage.cards
            : cachedMessage.cards,
      };
    },
  );
}

/* =========================================================
   Local Storage
========================================================= */

const CHAT_HISTORY_KEY =
  "blink_chat_history";
type CachedChatHistory = { version: 1; expiresAt: number; messages: ChatMessage[]; }; const CHAT_HISTORY_TTL_MS = 30 * 60 * 1000;

const CHAT_ASSISTANT_ROUTE_KEY =
  "blink_chat_assistant_route";


const FACE_ZONE_VALUES =
  new Set([
    "T字部位（額頭、鼻子）",
    "左臉頰區（含左眼周）",
    "右臉頰區（含右眼周）",
    "下巴區（嘴周、人中、下巴）",
  ]);


function isFaceZoneQuickReplyGroup(
  quickReplies: QuickReply[],
): boolean {
  return (
    quickReplies.length > 1 &&
    quickReplies.every(
      (quickReply) =>
        FACE_ZONE_VALUES.has(
          quickReply.value,
        ),
    )
  );
}


/* =========================================================
   Assistant Role Label

   首頁入口先使用 flow 顯示；一般聊天則在 Root Agent
   回傳實際 route 後切換為真正處理該輪需求的小幫手。
========================================================= */

function getAssistantRoleLabel(
  route: string,
): string {
  switch (
    route
  ) {
    case "product_search":
      return "我是產品小幫手，負責找出最適合您的產品！";

    case "skin_record":
      return "我是膚況紀錄小幫手，負責記錄並追蹤您的肌膚變化！";

    case "skin_consult":
      return "我是膚況諮詢小幫手，負責解答您的肌膚與成分問題！";

    case "customer_quiz":
      return "我是消費人格小幫手，負責分析您的購物偏好！";

    default:
      return "我是 BLINK AI 小幫手，正在判斷最適合處理您需求的服務！";
  }
}


function getAssistantRouteStorageKey(
  userId: string,
  conversationId: string,
): string {
  return (
    CHAT_ASSISTANT_ROUTE_KEY +
    ":" +
    userId +
    ":" +
    conversationId
  );
}


function getStoredAssistantRoute(
  userId: string,
  conversationId: string,
): string {
  if (
    typeof window === "undefined"
  ) {
    return "";
  }

  return (
    sessionStorage.getItem(
      getAssistantRouteStorageKey(
        userId,
        conversationId,
      ),
    ) ?? ""
  );
}


function saveAssistantRoute(
  userId: string,
  conversationId: string,
  route: string,
): void {
  if (
    typeof window === "undefined" ||
    !route ||
    route === "clarify"
  ) {
    return;
  }

  sessionStorage.setItem(
    getAssistantRouteStorageKey(
      userId,
      conversationId,
    ),
    route,
  );
}


function inferAssistantRouteFromHistory(
  history: ChatMessage[],
): string {
  for (
    let index = history.length - 1;
    index >= 0;
    index -= 1
  ) {
    const message =
      history[index];

    if (
      message.role !== "user"
    ) {
      continue;
    }

    const content =
      message.content.trim();

    if (!content) {
      continue;
    }

    if (
      /消費(?:者)?人格|購物人格|人格測驗|重新測驗/.test(
        content,
      )
    ) {
      return "customer_quiz";
    }

    const inferredRoute =
      classifyLocally(
        content,
      );

    if (
      inferredRoute !== "clarify"
    ) {
      return inferredRoute;
    }
  }

  return "";
}


/* =========================================================
   Chat Page Content
========================================================= */

function ChatPageContent() {
  const searchParams =
    useSearchParams();


  const router =
    useRouter();


  /*
   * conversation_id：
   *
   * 同一個 user_id 底下的
   * 某一個獨立對話。
   *
   * 舊網址沒有 conversation_id 時，
   * 使用 default，保留舊資料相容性。
   */

  const newConversationRequested =
    searchParams.get("new") === "1";

  const conversationId = newConversationRequested
    ? ""
    : (searchParams.get("conversation_id") || "default").trim() || "default";

  const isDraftConversation =
    searchParams.get("draft") === "1";

  useEffect(() => {
    draftCommittedRef.current = !isDraftConversation;
  }, [conversationId, isDraftConversation]);

  useEffect(() => {
    window.dispatchEvent(new CustomEvent("blink-active-conversation", { detail: conversationId }));
  }, [conversationId]);


  /* =======================================================
     Current Flow
  ======================================================= */

  const requestedFlow =
    useMemo(() => {
      const value =
        searchParams.get(
          "flow",
        );


      return isChatFlow(
        value,
      )
        ? value
        : null;
    }, [
      searchParams,
    ]);


  const flow: ChatFlow =
    requestedFlow ??
    "skin_consult";


  const config =
    CHAT_FLOW_CONFIG[
      flow
    ];


  const [
    activeAssistantRoute,
    setActiveAssistantRoute,
  ] =
    useState<string>(
      requestedFlow ??
      "clarify",
    );


  useEffect(
    () => {
      setActiveAssistantRoute(
        requestedFlow ??
        "clarify",
      );
    },
    [
      requestedFlow,
    ],
  );


  /* =======================================================
     Quiz Mode

     mode=start
     → 第一次測驗

     mode=retake
     → 重新測驗
  ======================================================= */

  const quizMode =
    searchParams.get(
      "mode",
    );


  /* =======================================================
     Greeting
  ======================================================= */

  const initialGreeting =
    flow ===
    "customer_quiz"
      ? (
          quizMode ===
          "retake"
            ? (
                "嗨～我們重新做一次消費人格測驗吧！" +
                "我會一次問你一題，請依照平常購買保養品時最接近你的想法回答就可以了 ♡"
              )
            : (
                "嗨～接下來我們來做個簡單的消費人格測驗吧！" +
                "我會一次問你一題，請依照平常購買保養品時最接近你的想法回答就可以了 ♡"
              )
        )
      : config.greeting;


  const loadingMessage =
    flow ===
    "skin_record"
      ? "BLINK AI 思考中，正在整理你的膚況"
      : "BLINK AI 思考中，正在為你整理需求";


  /* =======================================================
     Chat State
  ======================================================= */

  const [
    messages,
    setMessages,
  ] =
    useState<
      ChatMessage[]
    >([
      {
        id:
          "initial-greeting",

        role:
          "assistant",

        content:
          initialGreeting,
      },
    ]);


  /*
   * 是否已完成聊天歷史讀取。
   *
   * 避免頁面一載入時，
   * initial greeting 把舊紀錄覆蓋掉。
   */

  const [
    historyLoaded,
    setHistoryLoaded,
  ] =
    useState(
      false,
    );


  /*
   * 紀錄目前畫面已完成載入的 conversation_id。
   *
   * 避免切換對話瞬間，
   * 把上一個對話的 messages
   * 寫入新的 sessionStorage key。
   */

  const [
    loadedConversationId,
    setLoadedConversationId,
  ] =
    useState(
      "",
    );


  const [
    input,
    setInput,
  ] =
    useState(
      "",
    );


  const [
    isLoading,
    setIsLoading,
  ] =
    useState(
      false,
    );

  const [
    newConversationError,
    setNewConversationError,
  ] = useState("");


  const [
    quickReplySelections,
    setQuickReplySelections,
  ] =
    useState<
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

  const [
    showCustomerQuiz,
    setShowCustomerQuiz,
  ] =
    useState(
      false,
    );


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

  const [
    quizCompleted,
    setQuizCompleted,
  ] =
    useState(
      false,
    );


  /* =======================================================
     Chat User

     登入時：
     blink_user_id

     未登入時：
     blink_guest_user_id
  ======================================================= */

const [userId, setUserId] = useState(""); useEffect(() => { let cancelled = false; void resolveCurrentUserId().then((resolvedUserId) => { if (!cancelled) setUserId(resolvedUserId); }).catch(() => console.error("Unable to resolve chat identity")); return () => { cancelled = true; }; }, []);


  const chatHistoryKey =
    useMemo(
      () =>
        CHAT_HISTORY_KEY +
        ":" +
        userId +
        ":" +
        conversationId,
      [
        userId,
        conversationId,
      ],
    );


  const pendingChatKey = useMemo(
    () => getPendingChatKey(chatHistoryKey),
    [chatHistoryKey],
  );

  function beginChatRequest(
    message: string,
    displayMessage?: string,
    clientMessageId?: string,
  ): void {
    writePendingChatRequest(
      pendingChatKey,
      message,
      displayMessage,
      clientMessageId,
    );
    setIsLoading(true);
  }

  function finishChatRequest(): void {
    clearPendingChatRequest(
      pendingChatKey,
    );
    setIsLoading(false);
  }

  const autoSent = useRef(false);
  const newConversationStarted = useRef(false);
  const newConversationInFlight = useRef(false);
  const draftCommittedRef = useRef(false);
  const messageAreaRef = useRef<HTMLDivElement | null>(null);


  const initialMessage =
    searchParams.get(
      "message",
    );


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
      });
  }, [newConversationRequested, router, searchParams, userId]);

  useEffect(() => {
    let cancelled =
      false;


    /*
     * conversation_id 改變時，
     * 先停止自動儲存並清空舊畫面。
     */

    setHistoryLoaded(
      false,
    );

    setLoadedConversationId(
      "",
    );

    setMessages([
      {
        id:
          "initial-greeting",

        role:
          "assistant",

        content:
          initialGreeting,
      },
    ]);

    setInput(
      "",
    );

    setQuickReplySelections(
      {},
    );

    setShowCustomerQuiz(
      false,
    );

    setQuizCompleted(
      false,
    );

    autoSent.current =
      false;


    async function loadHistory() {
      if (
        !userId || !conversationId || isDraftConversation
      ) {
        setLoadedConversationId(
          conversationId,
        );

        setHistoryLoaded(
          true,
        );

        return;
      }


      let cachedHistory:
        ChatMessage[] = [];


      try {
        const saved =
          sessionStorage.getItem(
            chatHistoryKey,
          );
const parsed = saved ? (JSON.parse(saved) as CachedChatHistory) : null; if (parsed && parsed.version === 1 && Number.isFinite(parsed.expiresAt) && parsed.expiresAt > Date.now() && Array.isArray(parsed.messages)) { cachedHistory = dedupeConsecutiveMessages(parsed.messages.filter((message) => message.id !== "loading-indicator" && isVisibleChatMessage(message))); } else if (saved) { window.sessionStorage.removeItem(chatHistoryKey); }
      } catch (error) {
        console.error(
          "Load local chat history failed:",
          error,
        );
      }


      let restored:
        ChatMessage[] = [];


      try {
        const remote =
          dedupeConsecutiveMessages(
            (
              await getChatHistory(
                userId,
                conversationId,
              )
            ).filter(
              (message) =>
                (
                  message.role === "user" ||
                  message.role === "assistant"
                ) &&
                isVisibleChatMessage(message),
            ),
          );

        /*
         * The server owns content, order and identity.
         * Local data may only restore presentation fields
         * that the history endpoint does not persist yet.
         */
        restored =
          mergeServerHistoryWithCachedPresentation(
            remote,
            cachedHistory,
          );
      } catch (error) {
        console.error(
          "Load GetZep history failed:",
          error,
        );

        /* Offline/network fallback only. */
        restored = cachedHistory;
      }

      if (
        !cancelled
      ) {
        const restoredRoute =
          requestedFlow ??
          getStoredAssistantRoute(
            userId,
            conversationId,
          );

        const inferredRoute =
          restoredRoute ||
          inferAssistantRouteFromHistory(
            restored,
          );

        setActiveAssistantRoute(
          inferredRoute ||
          "clarify",
        );

        if (inferredRoute) {
          saveAssistantRoute(
            userId,
            conversationId,
            inferredRoute,
          );
        }

        if (
          restored.length >
          0
        ) {
          setMessages(
            restored,
          );
        }


      setLoadedConversationId(conversationId);
        setHistoryLoaded(
          true,
        );
      }
    }


    void loadHistory();


    return () => {
      cancelled =
        true;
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
    const pending =
      readPendingChatRequest(pendingChatKey);
    if (!pending) return;

    let cancelled = false;
    let timer: number | null =
      null;

    const ensureLoadingIndicator = () => {
      if (cancelled) return;
      setIsLoading(true);
      setMessages((current) => {
        const next = [...current];
        const hasPendingUser =
          next.some(
            (message) =>
              message.role === "user" &&
              (
                (
                  pending.clientMessageId &&
                  message.id ===
                    pending.clientMessageId
                ) ||
                (
                  message.requestContent ??
                  message.content
                ).trim() ===
                  pending.message.trim()
              ),
          );

        if (
          pending.displayMessage &&
          !hasPendingUser
        ) {
          next.push({
            id:
              pending.clientMessageId ||
              `pending-user-${pending.startedAt}`,
            role: "user",
            content: pending.displayMessage,
            requestContent: pending.message,
          });
        }

        if (
          !next.some(
            (message) =>
              message.id ===
              "loading-indicator",
          )
        ) {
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
        current.filter(
          (message) =>
            message.id !== "loading-indicator",
        ),
      );
    };

    async function pollForCompletedReply() {
      if (cancelled) return;

      try {
        const remote =
          dedupeConsecutiveMessages(
            (
              await getChatHistory(
                userId,
                conversationId,
              )
            ).filter((message) =>
              isVisibleChatMessage(message),
            ),
          );

        let pendingUserIndex = -1;
        for (
          let index = remote.length - 1;
          index >= 0;
          index -= 1
        ) {
          const message = remote[index];
          if (
            message.role === "user" &&
            message.content.trim() ===
              pending.message.trim()
          ) {
            pendingUserIndex = index;
            break;
          }
        }

        const completed =
          pendingUserIndex >= 0 &&
          remote
            .slice(pendingUserIndex + 1)
            .some(
              (message) =>
                message.role === "assistant",
            );

        if (completed && !cancelled) {
          const inferredRoute =
            requestedFlow ??
            inferAssistantRouteFromHistory(
              remote,
            );

          if (inferredRoute) {
            setActiveAssistantRoute(
              inferredRoute,
            );

            saveAssistantRoute(
              userId,
              conversationId,
              inferredRoute,
            );
          }

          clearPendingChatRequest(pendingChatKey);
          setMessages((current) =>
            mergeServerHistoryWithCachedPresentation(
              remote,
              current,
            ),
          );
          setLoadedConversationId(conversationId);
          setHistoryLoaded(true);
          setIsLoading(false);
          return;
        }
      } catch (error) {
        console.error(
          "Poll pending chat failed:",
          error,
        );
      }

      if (
        Date.now() - pending.startedAt >=
        CHAT_PENDING_TTL_MS
      ) {
        stopRestoredLoading();
        return;
      }

      ensureLoadingIndicator();
      timer = window.setTimeout(
        pollForCompletedReply,
        1500,
      );
    }

    ensureLoadingIndicator();
    void pollForCompletedReply();

    return () => {
      cancelled = true;
      if (timer !== null) {
        window.clearTimeout(timer);
      }
    };
  }, [
    conversationId,
    loadingMessage,
    pendingChatKey,
    requestedFlow,
    userId,
  ]);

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

     messages 每次改變，
     自動保存到 sessionStorage。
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
      loadedConversationId !==
        conversationId
    ) {
      return;
    }


    try {
      const messagesToSave =
        messages.filter(
          (
            message,
          ) =>
            message.id !==
              "loading-indicator" &&
            isVisibleChatMessage(
              message,
            ),
        );


      sessionStorage.setItem(
        chatHistoryKey,
JSON.stringify({ version: 1, expiresAt: Date.now() + CHAT_HISTORY_TTL_MS, messages: messagesToSave } satisfies CachedChatHistory),
);
    } catch (
      error
    ) {
      console.error(
        "Save chat history failed:",
        error,
      );
    }
  }, [
    messages,
    historyLoaded,
    chatHistoryKey,
    userId,
    conversationId,
    loadedConversationId,
  ]);


  /* =======================================================
     Send Normal Message

     一般聊天：
     → sendRootMessage()
     → Root Agent
  ======================================================= */

  async function sendMessage(
    text: string,
    showUserMessage = true,
  ) {
    // This ID is both the displayed user-message ID (when applicable) and
    // the idempotency key for this single send action.  It must survive a
    // retry of this action so the backend never starts a second AI request.
    const clientMessageId = crypto.randomUUID();

    setMessages(
      (current) => {
        const next = showUserMessage
          ? [...current]
          : current.filter(
              (message) =>
                message.id !==
                "initial-greeting",
            );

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
      },
    );

    beginChatRequest(
      text,
      showUserMessage
        ? text
        : undefined,
      clientMessageId,
    );


    try {
      const res =
        await sendRootMessage({
          message:
            text,

          userId,

          conversationId,

          idempotencyKey:
            clientMessageId,

          flow:
            requestedFlow ??
            undefined,
        });

      if (isDraftConversation && !draftCommittedRef.current) {
        draftCommittedRef.current = true;
        const params = new URLSearchParams(searchParams.toString());
        params.delete("draft");
        params.delete("new");
        window.history.replaceState(null, "", "/chat?" + params.toString());
        window.dispatchEvent(new Event("blink-conversations-updated"));
      }


      setActiveAssistantRoute(
        res.route,
      );

      saveAssistantRoute(
        userId,
        conversationId,
        res.route,
      );


      setMessages(
        (
          current,
        ) => [
          ...current.filter(
            (
              message,
            ) =>
              message.id !==
              "loading-indicator",
          ),

          {
            id:
              crypto.randomUUID(),

            role:
              "assistant",

            content:
              res.reply,

            created_at: new Date().toISOString(),

            quickReplies:
              res.cards?.length
                ? []
                : (
                    res.quick_replies ??
                    []
                  ),

            cards:
              res.cards ??
              [],
          },
        ],
      );
    } catch (
      error
    ) {
      console.error(
        "Send message failed:",
        error,
      );


      setMessages(
        (
          current,
        ) => [
          ...current.filter(
            (
              message,
            ) =>
              message.id !==
              "loading-indicator",
          ),

          {
            id:
              crypto.randomUUID(),

            role:
              "assistant",

            content:
              "抱歉，系統忙碌中，請稍後再試一次 🙏",
          },
        ],
      );
    } finally {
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
  ) {
    beginChatRequest(
      value,
      displayMessage,
      clientMessageId,
    );


    try {
      const res =
        await sendRootMessage({
          message:
            value,

          userId,

          conversationId,

          idempotencyKey:
            clientMessageId,

          flow:
            requestedFlow ??
            undefined,
        });

      if (isDraftConversation && !draftCommittedRef.current) {
        draftCommittedRef.current = true;
        const params = new URLSearchParams(searchParams.toString());
        params.delete("draft");
        params.delete("new");
        window.history.replaceState(null, "", "/chat?" + params.toString());
        window.dispatchEvent(new Event("blink-conversations-updated"));
      }


      setActiveAssistantRoute(
        res.route,
      );

      saveAssistantRoute(
        userId,
        conversationId,
        res.route,
      );


      setMessages(
        (
          current,
        ) => [
          ...current.filter(
            (
              message,
            ) =>
              message.id !==
              "loading-indicator",
          ),

          {
            id:
              crypto.randomUUID(),

            role:
              "assistant",

            content:
              res.reply,

            created_at: new Date().toISOString(),

            quickReplies:
              res.cards?.length
                ? []
                : (
                    res.quick_replies ??
                    []
                  ),

            cards:
              res.cards ??
              [],
          },
        ],
      );
    } catch (
      error
    ) {
      console.error(
        "Quick reply failed:",
        error,
      );


      setMessages(
        (
          current,
        ) => [
          ...current.filter(
            (
              message,
            ) =>
              message.id !==
              "loading-indicator",
          ),

          {
            id:
              crypto.randomUUID(),

            role:
              "assistant",

            content:
              "抱歉，系統忙碌中，請稍後再試一次 🙏",
          },
        ],
      );
    } finally {
      finishChatRequest();
    }
  }


  /* =======================================================
     Option
  ======================================================= */

  function handleOption(
    label: string,
    value: string,
  ) {
    if (
      isLoading
    ) {
      return;
    }


    const opensSkinReport =
      value === "open_skin_report" ||
      value === "我要看膚況分析表" ||
      value === "我要看膚況分析報告";


    if (opensSkinReport) {
      router.push(
        "/skin-report",
      );

      return;
    }


    const clientMessageId =
      crypto.randomUUID();

    setMessages(
      (current) => [
        ...current,
        {
          id: clientMessageId,
          role: "user",
          content: label,
          requestContent: value,
          created_at: new Date().toISOString(),
        },
        {
          id: "loading-indicator",
          role: "assistant",
          content: loadingMessage,
        },
      ],
    );

    void sendQuickReply(
      value,
      label,
      clientMessageId,
    );
  }


  function toggleQuickReplySelection(
    messageId: string,
    value: string,
  ) {
    if (isLoading) {
      return;
    }


    setQuickReplySelections(
      (current) => {
        const selected =
          current[messageId] ??
          [];

        const next =
          selected.includes(value)
            ? selected.filter(
                (item) =>
                  item !== value,
              )
            : [
                ...selected,
                value,
              ];

        return {
          ...current,
          [messageId]: next,
        };
      },
    );
  }


  function submitQuickReplySelection(
    messageId: string,
    quickReplies: QuickReply[],
  ) {
    const selectedValues =
      quickReplySelections[
        messageId
      ] ?? [];

    const selectedReplies =
      quickReplies.filter(
        (quickReply) =>
          selectedValues.includes(
            quickReply.value,
          ),
      );

    if (
      isLoading ||
      selectedReplies.length === 0
    ) {
      return;
    }


    setQuickReplySelections(
      (current) => {
        const next = {
          ...current,
        };

        delete next[messageId];
        return next;
      },
    );


    handleOption(
      selectedReplies
        .map(
          (quickReply) =>
            quickReply.label,
        )
        .join("、"),
      selectedReplies
        .map(
          (quickReply) =>
            quickReply.value,
        )
        .join("、"),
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
    if (
      !userId ||
      isLoading ||
      newConversationInFlight.current
    ) {
      return;
    }


    newConversationInFlight.current = true;
    setNewConversationError("");
    setIsLoading(
      true,
    );


    try {
      /*
       * 建立新的 conversation_id。
       *
       * 舊 conversation 不刪除，
       * 因此仍會保留在側邊欄。
       */

      const conversation =
        await createConversation(
          userId,
        );


      const params =
        new URLSearchParams();


      params.set(
        "flow",
        flow,
      );


      params.set(
        "conversation_id",
        conversation
          .conversation_id,
      );


      if (
        quizMode
      ) {
        params.set(
          "mode",
          quizMode,
        );
      }


      /*
       * 通知 AppShell：
       * 對話清單需要重新整理。
       */

      window.dispatchEvent(
        new Event(
          "blink-conversations-updated",
        ),
      );


      router.push(
        `/chat?${params.toString()}`,
      );

    } catch (
      error
    ) {
      console.error(
        "Create conversation failed:",
        error,
      );

    } finally {
      newConversationInFlight.current = false;
      setIsLoading(
        false,
      );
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
    if (
      !historyLoaded ||
      newConversationRequested ||
      !conversationId
    ) {
      return;
    }


    setInput(
      "",
    );


    setShowCustomerQuiz(
      false,
    );


    setQuizCompleted(
      false,
    );


    autoSent.current =
      false;
  }, [
    flow,
    quizMode,
    historyLoaded,
  ]);

  useEffect(() => {
    if (
      !historyLoaded ||
      flow !==
        "customer_quiz" ||
      !userId
    ) {
      return;
    }

    const savedDraft =
      readSession<unknown | null>(
        `blink-customer-quiz-draft:${userId}`,
        null,
      );

    if (
      savedDraft
    ) {
      setShowCustomerQuiz(
        true,
      );

      setQuizCompleted(
        false,
      );
    }
  }, [
    flow,
    historyLoaded,
    userId,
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
      !historyLoaded ||
      newConversationRequested ||
      !conversationId
    ) {
      return;
    }


    /*
     * Customer Quiz 完全由前端 Quiz UI 處理。
     */

    if (
      flow ===
      "customer_quiz"
    ) {
      return;
    }


    const entryMessage =
      initialMessage ??
      (
        flow ===
        "skin_record"
          ? "cycle_skin_tracking"
          : null
      );


    if (
      entryMessage &&
      !autoSent.current &&
      messages.length === 1 &&
      messages[0]?.id ===
        "initial-greeting"
    ) {
      autoSent.current =
        true;


      void sendMessage(
        entryMessage,

        entryMessage !==
          "cycle_skin_tracking",
      );
    }

    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    flow,
    initialMessage,
    historyLoaded,
    messages,
    newConversationRequested,
    conversationId,
  ]);


  /* =======================================================
     Submit
  ======================================================= */

  async function handleSubmit(
    event:
      FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();


    const trimmed =
      input.trim();


    if (
      !trimmed ||
      isLoading
    ) {
      return;
    }


    setInput(
      "",
    );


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

    if (
      flow ===
        "customer_quiz" &&
      !showCustomerQuiz
    ) {
      setMessages(
        (
          current,
        ) => [
          ...current,

          {
            id:
              crypto.randomUUID(),

            role:
              "user",

            content:
              trimmed,
          },

          {
            id:
              crypto.randomUUID(),

            role:
              "assistant",

            content:
              "好～那我們開始吧 ♡",
          },
        ],
      );


      setShowCustomerQuiz(
        true,
      );


      setQuizCompleted(
        false,
      );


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

    if (
      flow ===
        "customer_quiz" &&
      showCustomerQuiz &&
      quizCompleted
    ) {
      setShowCustomerQuiz(
        false,
      );


      setQuizCompleted(
        false,
      );


      void sendMessage(
        trimmed,
      );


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

    void sendMessage(
      trimmed,
    );
  }


  /* =======================================================
     Render
  ======================================================= */

  return (
    <main className="pure-chat-page">

      <section className="retro-chat-panel">

        {/* =========================
            Header
        ========================== */}

        <header className="chat-panel-header">

          <div className="chat-assistant">

            <div
              className="chat-avatar"
              aria-hidden="true"
            >
              B
            </div>


            <div>

              <h1>
                {config.assistantName}
              </h1>


              <p className="assistant-role-status">
                {getAssistantRoleLabel(
                  activeAssistantRoute,
                )}
              </p>

            </div>

          </div>


          <button
            type="button"
            className="end-chat-button"
            disabled={isLoading}
            aria-busy={isLoading}
            onClick={() =>
              void handleEndChat()
            }
          >
            ＋ 新對話
          </button>
          {newConversationError && (
            <p className="chat-navigation-error" role="alert">{newConversationError}</p>
          )}

        </header>


        {/* =========================
            Message Area
        ========================== */}

        <div className="chat-message-area" ref={messageAreaRef}>

          {messages.map(
            (
              message,
            ) => (

              <div
                key={
                  message.id
                }
                className={
                  `chat-row chat-row--${message.role}`
                }
              >

                {message.role ===
                  "assistant" && (

                  <div
                    className="message-avatar"
                    aria-hidden="true"
                  >
                    B
                  </div>

                )}


                <div
                  className={
                    `chat-bubble chat-bubble--${message.role}`
                  }
                >

                  {message.id ===
                  "loading-indicator" ? (
                    <span
                      className="chat-thinking-status"
                      role="status"
                      aria-live="polite"
                    >
                      {message.content.replace(
                        /\.{3}$/,
                        "",
                      )}
                      <span
                        className="chat-thinking-dots"
                        aria-hidden="true"
                      >
                        <span />
                        <span />
                        <span />
                      </span>
                    </span>
                  ) : (
                    message.content
                  )}


                  {message.created_at && !Number.isNaN(Date.parse(message.created_at)) && (
                    <time className="chat-message-time" dateTime={message.created_at}>
                      {new Date(message.created_at).toLocaleString("zh-TW", {
                        month: "2-digit", day: "2-digit",
                        hour: "2-digit", minute: "2-digit", hourCycle: "h23",
                      })}
                    </time>
                  )}

                  {/* =========================
                      Tracking Cards
                  ========================== */}

                  {message.role ===
                    "assistant" &&
                    message.cards &&
                    message.cards.length >
                      0 && (

                    <div
                      className="tracking-card-stack"
                      aria-label="膚況互動字卡"
                    >

                      {message.cards.map(
                        (
                          card,
                          cardIndex,
                        ) => (

                          <section
                            className={
                              `tracking-card tracking-card-${card.type}`
                            }
                            key={
                              `${card.type}-${card.title}-${cardIndex}`
                            }
                          >

                            <span className="tracking-card-kicker">

                              {card.type ===
                              "choice"
                                ? "CHOOSE"
                                : "REVIEW"}

                            </span>


                            <h3>
                              {card.title}
                            </h3>


                            {card.type ===
                            "choice" ? (

                              <div className="tracking-card-options">

                                {card.options.map(
                                  (
                                    option,
                                  ) => (

                                    <button
                                      key={
                                        `${option.label}-${option.value}`
                                      }
                                      type="button"
                                      disabled={
                                        isLoading
                                      }
                                      onClick={() =>
                                        handleOption(
                                          option.label,
                                          option.value,
                                        )
                                      }
                                    >
                                      {option.label}
                                    </button>

                                  ),
                                )}

                              </div>

                            ) : (

                              <>

                                <dl className="tracking-summary-fields">

                                  {card.fields.map(
                                    (
                                      field,
                                    ) => (

                                      <div
                                        key={
                                          `${field.label}-${field.value}`
                                        }
                                      >

                                        <dt>
                                          {field.label}
                                        </dt>

                                        <dd>
                                          {field.value}
                                        </dd>

                                      </div>

                                    ),
                                  )}

                                </dl>


                                <div className="tracking-card-actions">

                                  {card.actions.map(
                                    (
                                      action,
                                    ) => (

                                      <button
                                        key={
                                          `${action.label}-${action.value}`
                                        }
                                        type="button"
                                        className={
                                          action.value ===
                                          "確認"
                                            ? "is-primary"
                                            : ""
                                        }
                                        disabled={
                                          isLoading
                                        }
                                        onClick={() =>
                                          handleOption(
                                            action.label,
                                            action.value,
                                          )
                                        }
                                      >
                                        {action.label}
                                      </button>

                                    ),
                                  )}

                                </div>

                              </>

                            )}

                          </section>

                        ),
                      )}

                    </div>

                  )}


                  {/* =========================
                      Quick Replies
                  ========================== */}

                  {message.role ===
                    "assistant" &&
                    message.quickReplies &&
                    message.quickReplies.length >
                      0 && (

                    message.quickReplies
                      .map(
                        (
                          quickReply,
                        ) =>
                          quickReply.label,
                      )
                      .join(",") ===
                    "1,2,3,4,5" ? (

                      <SeveritySlider
                        disabled={
                          isLoading
                        }

                        onSubmit={(
                          percentage,
                        ) => {

                          const severity =
                            Math.min(
                              5,
                              Math.max(
                                1,
                                Math.ceil(
                                  percentage /
                                    20,
                                ),
                              ),
                            );


                          const clientMessageId =
                            crypto.randomUUID();
                          const displayMessage =
                            `嚴重程度 ${percentage}%`;
                          const requestContent =
                            String(severity);

                          setMessages(
                            (current) => [
                              ...current,
                              {
                                id: clientMessageId,
                                role: "user",
                                content: displayMessage,
                                requestContent,
                              },
                              {
                                id: "loading-indicator",
                                role: "assistant",
                                content:
                                  "BLINK AI 思考中…",
                              },
                            ],
                          );

                          void sendQuickReply(
                            requestContent,
                            displayMessage,
                            clientMessageId,
                          );
                        }}
                      />

                    ) : isFaceZoneQuickReplyGroup(
                      message.quickReplies,
                    ) ? (

                      <div
                        className="quick-replies quick-replies--multi"
                      >

                        <p className="quick-replies__hint">
                          可以選不只一個，也可以直接在下方用自己的話描述
                        </p>


                        {message.quickReplies.map(
                          (quickReply) => {
                            const selected =
                              (
                                quickReplySelections[
                                  message.id
                                ] ?? []
                              ).includes(
                                quickReply.value,
                              );

                            return (
                              <button
                                key={
                                  quickReply.value
                                }
                                type="button"
                                className={
                                  selected
                                    ? "quick-reply-option is-selected"
                                    : "quick-reply-option"
                                }
                                aria-pressed={
                                  selected
                                }
                                disabled={
                                  isLoading
                                }
                                onClick={() =>
                                  toggleQuickReplySelection(
                                    message.id,
                                    quickReply.value,
                                  )
                                }
                              >
                                {quickReply.label}
                              </button>
                            );
                          },
                        )}


                        <button
                          type="button"
                          className="quick-reply-submit"
                          disabled={
                            isLoading ||
                            (
                              quickReplySelections[
                                message.id
                              ] ?? []
                            ).length === 0
                          }
                          onClick={() =>
                            submitQuickReplySelection(
                              message.id,
                              message.quickReplies ?? [],
                            )
                          }
                        >
                          就記這些部位（{
                            (
                              quickReplySelections[
                                message.id
                              ] ?? []
                            ).length
                          }）
                        </button>

                      </div>

                    ) : (

                      <div
                        className="quick-replies"
                        style={{
                          display:
                            "flex",

                          flexWrap:
                            "wrap",

                          gap:
                            "8px",

                          marginTop:
                            "12px",
                        }}
                      >

                        {message.quickReplies.map(
                          (
                            quickReply,
                          ) => (

                            <button
                              key={
                                quickReply.value
                              }
                              type="button"
                              disabled={
                                isLoading
                              }
                              onClick={() =>
                                handleOption(
                                  quickReply.label,
                                  quickReply.value,
                                )
                              }
                              style={{
                                padding:
                                  "6px 14px",

                                borderRadius:
                                  "16px",

                                border:
                                  "1px solid #b48ead",

                                background:
                                  "#fff",

                                color:
                                  "#6b4f7a",

                                cursor:
                                  "pointer",

                                fontSize:
                                  "14px",
                              }}
                            >
                              {quickReply.label}
                            </button>

                          ),
                        )}

                      </div>

                    )
                  )}

                </div>

              </div>

            ),
          )}


          {/* =========================
              Customer Quiz

              Quiz 完成後不會立刻消失。

              等使用者開始下一個正常對話時，
              才由 handleSubmit 關閉。
          ========================== */}

          {flow ===
            "customer_quiz" &&
          showCustomerQuiz ? (

            <CustomerQuiz
              onCompletedChange={
                setQuizCompleted
              }
            />

          ) : null}

        </div>


        {/* =========================
            Input Form
        ========================== */}

        <form
          className="chat-input-form"
          onSubmit={
            handleSubmit
          }
        >

          <textarea
            onKeyDown={(
              event,
            ) => {

              if (
                event.key ===
                  "Enter" &&
                !event.shiftKey &&
                !event.nativeEvent
                  .isComposing
              ) {
                event.preventDefault();


                event.currentTarget
                  .form
                  ?.requestSubmit();
              }

            }}

            value={
              input
            }

            onChange={(
              event,
            ) =>
              setInput(
                event.target.value,
              )
            }

            placeholder={
              flow ===
                "customer_quiz" &&
              !showCustomerQuiz
                ? "回覆後開始測驗..."
                : config.inputPlaceholder
            }

            rows={1}
          />


          <button
            type="submit"
            className="chat-send-button"
            aria-label="傳送訊息"
            disabled={
              isLoading
            }
          >
            ➤
          </button>

        </form>

      </section>

    </main>
  );
}


/* =========================================================
   Page
========================================================= */

export default function ChatPage() {
  return (
    <Suspense
      fallback={

        <main className="pure-chat-page">

          <section className="retro-chat-panel">

            <div className="chat-message-area">
              BLINK AI 聊天載入中…
            </div>

          </section>

        </main>

      }
    >

      <ChatPageContent />

    </Suspense>
  );
}


/* =========================================================
   Severity Slider
========================================================= */

function SeveritySlider({
  onSubmit,
  disabled,
}: {
  onSubmit:
    (
      percentage:
        number,
    ) => void;

  disabled:
    boolean;
}) {
  const [
    val,
    setVal,
  ] =
    useState(
      50,
    );


  const [
    sent,
    setSent,
  ] =
    useState(
      false,
    );


  return (
    <div
      style={{
        marginTop:
          "12px",

        maxWidth:
          "320px",
      }}
    >

      <div
        style={{
          display:
            "flex",

          justifyContent:
            "space-between",

          fontSize:
            "12px",

          color:
            "#6b4f7a",
        }}
      >

        <span>
          1
        </span>

        <span>
          50
        </span>

        <span>
          100
        </span>

      </div>


      <input
        type="range"
        min={1}
        max={100}
        value={
          val
        }
        disabled={
          disabled ||
          sent
        }
        onChange={(
          event,
        ) =>
          setVal(
            Number(
              event.target.value,
            ),
          )
        }
        style={{
          width:
            "100%",

          height:
            "6px",

          borderRadius:
            "3px",

          appearance:
            "none",

          outline:
            "none",

          background:
            `linear-gradient(
              to right,
              #b8e6d5 0%,
              #7fd4b8 ${val}%,
              #e8e8e8 ${val}%,
              #e8e8e8 100%
            )`,

          accentColor:
            "#7fd4b8",

          cursor:
            sent
              ? "default"
              : "pointer",
        }}
      />


      <div
        style={{
          display:
            "flex",

          alignItems:
            "center",

          justifyContent:
            "space-between",

          marginTop:
            "6px",
        }}
      >

        <span
          style={{
            fontSize:
              "13px",

            color:
              "#6b4f7a",
          }}
        >
          嚴重程度：
          {val}%
        </span>


        <button
          type="button"
          disabled={
            disabled ||
            sent
          }
          onClick={() => {
            setSent(
              true,
            );


            onSubmit(
              val,
            );
          }}
          style={{
            padding:
              "4px 14px",

            borderRadius:
              "14px",

            border:
              "1px solid #7fd4b8",

            background:
              sent
                ? "#e8e8e8"
                : "#fff",

            color:
              "#3d8b70",

            fontSize:
              "13px",

            cursor:
              sent
                ? "default"
                : "pointer",
          }}
        >

          {sent
            ? "已送出"
            : "確定"}

        </button>

      </div>

    </div>
  );
}
