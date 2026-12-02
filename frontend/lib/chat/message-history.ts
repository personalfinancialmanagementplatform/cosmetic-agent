import { classifyLocally } from "@/lib/api";
import type {
  ChatCard,
  QuickReply,
  RecommendationProductEvidence,
} from "@/types";
import { sanitizeRecommendationProducts } from "@/lib/chat/recommendation-evidence";
export function uniqueQuickReplies(replies: QuickReply[]): QuickReply[] {
  const seen = new Set<string>();
  return replies.filter((reply) => {
    if (seen.has(reply.value)) {
      return false;
    }
    seen.add(reply.value);
    return true;
  });
}
export interface ChatMessage {
  id: string;
  created_at?: string;
  role: "assistant" | "user";
  content: string;
  /* Friendly label shown for a backend quick-reply value. */
  requestContent?: string;
  quickReplies?: QuickReply[];
  cards?: ChatCard[];
  products?: RecommendationProductEvidence[];
}
export function parseMessageDate(value?: string): Date | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}
export function localDayKey(date: Date): string {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}
export function localDayNumber(date: Date): number {
  return Date.UTC(date.getFullYear(), date.getMonth(), date.getDate());
}
export function formatMessageDateLabel(value: string): string {
  const date = parseMessageDate(value);
  if (!date) return "";
  const today = new Date();
  const dayDifference = Math.round(
    (localDayNumber(today) - localDayNumber(date)) / (24 * 60 * 60 * 1000),
  );
  if (dayDifference === 0) return "今天";
  if (dayDifference === 1) return "昨天";
  const weekday = date.toLocaleDateString("zh-TW", { weekday: "short" });
  return `${date.getMonth() + 1}/${date.getDate()}（${weekday}）`;
}
export function formatMessageTime(value: string): string {
  const date = parseMessageDate(value);
  if (!date) return "";
  return date.toLocaleTimeString("zh-TW", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
}
export function shouldShowDateDivider(
  messages: ChatMessage[],
  index: number,
): boolean {
  const currentDate = parseMessageDate(messages[index]?.created_at);
  if (!currentDate) return false;
  const currentKey = localDayKey(currentDate);
  for (let previousIndex = index - 1; previousIndex >= 0; previousIndex -= 1) {
    const previousDate = parseMessageDate(messages[previousIndex]?.created_at);
    if (previousDate) {
      return localDayKey(previousDate) !== currentKey;
    }
  }
  return true;
}
export const FACE_ZONE_LABELS: Record<string, string> = {
  t_zone: "T字部位（額頭、鼻子）",
  left_cheek: "左臉頰區（含左眼周）",
  right_cheek: "右臉頰區（含右眼周）",
  chin: "下巴區（嘴周、人中、下巴）",
};
export const INTERNAL_ACTION_LABELS: Record<string, string> = {
  confirm_yes: "✅ 對，就是這樣",
  confirm_no: "❌ 需要調整",
  cycle_more: "調整推薦條件",
  cycle_replace_batch: "調整推薦條件",
  cycle_change_category: "調整推薦條件",
  cycle_change_condition: "調整推薦條件",
  cycle_rank_feedback: "排序不對，幫我調整",
};
export const HIDDEN_INTERNAL_USER_MESSAGES = new Set(["cycle_skin_tracking"]);
export const SKIN_RECORD_ENTRY_PROMPT =
  "嗨～一起看看今天的肌膚在說什麼吧 ♡ 最近有哪個變化讓你特別在意？你可以直接說完整一點，例如「這兩天下巴冒了幾顆痘，摸起來有點痛」。";
export const SKIN_RECORD_QUICK_REPLIES: QuickReply[] = [
  { label: "痘痘", value: "痘痘" },
  { label: "乾燥", value: "乾燥" },
  { label: "泛紅", value: "泛紅" },
  { label: "出油", value: "出油" },
  { label: "搔癢", value: "搔癢" },
  { label: "斑點", value: "斑點" },
  { label: "痘疤", value: "痘疤" },
  { label: "其他狀況…", value: "其他狀況…" },
];
export function isVisibleChatMessage(message: ChatMessage): boolean {
  const content = message.content.trim();
  return !(
    message.role === "user" &&
    (HIDDEN_INTERNAL_USER_MESSAGES.has(content) ||
      (content.startsWith("cycle_") && !(content in INTERNAL_ACTION_LABELS)))
  );
}
export function normalizeInternalActionMessage(
  message: ChatMessage,
): ChatMessage {
  if (message.role !== "user") {
    return {
      ...message,
      products: sanitizeRecommendationProducts(message.products),
    };
  }
  const action = message.content.trim();
  const zoneValues = action.split(/[、,]/).map((value) => value.trim());
  const zoneLabel =
    zoneValues.length > 0 &&
    zoneValues.every((value) => value in FACE_ZONE_LABELS)
      ? zoneValues.map((value) => FACE_ZONE_LABELS[value]).join("、")
      : "";
  const label = INTERNAL_ACTION_LABELS[action] || zoneLabel;
  return label
    ? {
        ...message,
        content: label,
        requestContent: action,
      }
    : message;
}
export function dedupeConsecutiveMessages(
  messages: ChatMessage[],
): ChatMessage[] {
  const seenMessageIds = new Set<string>();
  let skinRecordEntrySeen = false;
  return messages.reduce<ChatMessage[]>((result, originalMessage, index) => {
    const providedId =
      typeof originalMessage.id === "string" ? originalMessage.id.trim() : "";
    const messageId =
      providedId || ["history", originalMessage.role, index].join("-");
    const message = {
      ...originalMessage,
      id: messageId,
    };
    if (seenMessageIds.has(messageId)) {
      return result;
    }
    if (
      message.role === "assistant" &&
      message.content.trim() === SKIN_RECORD_ENTRY_PROMPT
    ) {
      if (skinRecordEntrySeen) {
        return result;
      }
      skinRecordEntrySeen = true;
    }
    seenMessageIds.add(messageId);
    result.push(message);
    return result;
  }, []);
}
export function mergeServerHistoryWithCachedPresentation(
  serverHistory: ChatMessage[],
  cachedHistory: ChatMessage[],
): ChatMessage[] {
  const usedCachedIndexes = new Set<number>();
  return serverHistory.map((serverMessage) => {
    const cachedIndex = cachedHistory.findIndex((cachedMessage, index) => {
      if (
        usedCachedIndexes.has(index) ||
        cachedMessage.role !== serverMessage.role
      ) {
        return false;
      }
      if (cachedMessage.id === serverMessage.id) {
        return true;
      }
      const cachedCanonicalContent =
        cachedMessage.role === "user"
          ? (cachedMessage.requestContent ?? cachedMessage.content)
          : cachedMessage.content;
      return cachedCanonicalContent.trim() === serverMessage.content.trim();
    });
    if (cachedIndex < 0) {
      return serverMessage;
    }
    usedCachedIndexes.add(cachedIndex);
    const cachedMessage = cachedHistory[cachedIndex];
    const canRestoreUserLabel =
      serverMessage.role === "user" &&
      cachedMessage.requestContent?.trim() === serverMessage.content.trim();
    return {
      ...serverMessage,
      created_at: serverMessage.created_at || cachedMessage.created_at,
      content: canRestoreUserLabel
        ? cachedMessage.content
        : serverMessage.content,
      requestContent: cachedMessage.requestContent,
      quickReplies:
        serverMessage.quickReplies !== undefined
          ? serverMessage.quickReplies
          : cachedMessage.quickReplies,
      cards:
        serverMessage.cards !== undefined
          ? serverMessage.cards
          : cachedMessage.cards,
    };
  });
}
export const CHAT_HISTORY_KEY = "blink_chat_history";
export type CachedChatHistory = {
  version: 1;
  expiresAt: number;
  messages: ChatMessage[];
};
export const CHAT_HISTORY_TTL_MS = 30 * 60 * 1000;
export const CHAT_ASSISTANT_ROUTE_KEY = "blink_chat_assistant_route";
export const FACE_ZONE_VALUES = new Set([
  "t_zone",
  "left_cheek",
  "right_cheek",
  "chin",
  "T字部位（額頭、鼻子）",
  "左臉頰區（含左眼周）",
  "右臉頰區（含右眼周）",
  "下巴區（嘴周、人中、下巴）",
]);
export function isNumericSeverityQuickReplies(
  quickReplies: QuickReply[],
): boolean {
  return (
    quickReplies.length === 5 &&
    quickReplies.every((reply, index) => reply.value === String(index + 1))
  );
}
export function isFaceZoneQuickReplyGroup(quickReplies: QuickReply[]): boolean {
  return (
    quickReplies.length > 1 &&
    quickReplies.every((quickReply) => FACE_ZONE_VALUES.has(quickReply.value))
  );
}
export function getAssistantRoleLabel(route: string): string {
  switch (route) {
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
export function getAssistantRouteStorageKey(
  userId: string,
  conversationId: string,
): string {
  return CHAT_ASSISTANT_ROUTE_KEY + ":" + userId + ":" + conversationId;
}
export function getStoredAssistantRoute(
  userId: string,
  conversationId: string,
): string {
  if (typeof window === "undefined") {
    return "";
  }
  return (
    sessionStorage.getItem(
      getAssistantRouteStorageKey(userId, conversationId),
    ) ?? ""
  );
}
export function saveAssistantRoute(
  userId: string,
  conversationId: string,
  route: string,
): void {
  if (typeof window === "undefined" || !route || route === "clarify") {
    return;
  }
  sessionStorage.setItem(
    getAssistantRouteStorageKey(userId, conversationId),
    route,
  );
}
export function inferAssistantRouteFromHistory(history: ChatMessage[]): string {
  for (let index = history.length - 1; index >= 0; index -= 1) {
    const message = history[index];
    if (message.role !== "user") {
      continue;
    }
    const content = message.content.trim();
    if (!content) {
      continue;
    }
    if (/消費(?:者)?人格|購物人格|人格測驗|重新測驗/.test(content)) {
      return "customer_quiz";
    }
    const inferredRoute = classifyLocally(content);
    if (inferredRoute !== "clarify") {
      return inferredRoute;
    }
  }
  return "";
}
