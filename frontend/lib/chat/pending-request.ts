export const CHAT_PENDING_KEY_PREFIX = "blink_chat_pending_v1";
export const CHAT_PENDING_TTL_MS = 5 * 60 * 1000;
export type PendingChatRequest = {
  message: string;
  displayMessage?: string;
  clientMessageId?: string;
  requestId?: string;
  startedAt: number;
};
export function getPendingChatKey(chatHistoryKey: string): string {
  return CHAT_PENDING_KEY_PREFIX + ":" + chatHistoryKey;
}
export function readPendingChatRequest(key: string): PendingChatRequest | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const raw = window.sessionStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<PendingChatRequest>;
    if (
      typeof parsed.message !== "string" ||
      typeof parsed.startedAt !== "number" ||
      Date.now() - parsed.startedAt > CHAT_PENDING_TTL_MS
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
export function writePendingChatRequest(
  key: string,
  message: string,
  displayMessage?: string,
  clientMessageId?: string,
  requestId?: string,
): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(
    key,
    JSON.stringify({
      message,
      displayMessage,
      clientMessageId,
      requestId,
      startedAt: Date.now(),
    } satisfies PendingChatRequest),
  );
}
export function clearPendingChatRequest(key: string): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(key);
}
