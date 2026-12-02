import { type ChatFlow } from "@/lib/chat-flow";
import { sendRootMessageStream, ChatRequestRejectedError } from "@/lib/api";
export function isConversationBootstrapMessage(message: string): boolean {
  return new Set([
    "cycle_skin_tracking",
    "我要記錄膚況",
    "我要紀錄膚況",
    "我要記錄今天的膚況",
    "我要紀錄今天的膚況",
    "開始記錄膚況",
    "開始紀錄膚況",
  ]).has(message.trim());
}
export function previewConversationTitle(
  message: string,
  flow: ChatFlow | null,
): string {
  const normalized = message.trim().replace(/\s+/g, " ");
  const core = normalized.slice(0, 12) || "新對話";
  const inferredFlow =
    flow && flow !== "auto"
      ? flow
      : /記錄|紀錄|追蹤|今天.*膚況|膚況.*今天/.test(normalized)
        ? "skin_record"
        : /找|推薦|挑|比較|預算|價格|產品|商品|面膜|防曬|洗面|精華|乳液|化妝水/.test(
              normalized,
            )
          ? "product_search"
          : /為什麼|怎麼|如何|成分|痘|粉刺|泛紅|乾燥|脫皮|刺痛|敏感|出油|毛孔|搔癢|斑|疤/.test(
                normalized,
              )
            ? "skin_consult"
            : "auto";
  const prefix =
    inferredFlow === "skin_record"
      ? "膚況紀錄"
      : inferredFlow === "skin_consult"
        ? "膚況諮詢"
        : inferredFlow === "product_search"
          ? "找產品"
          : inferredFlow === "customer_quiz"
            ? "消費測驗"
            : "";
  return prefix ? prefix + "｜" + core : core;
}
export function getChatFailureMessage(error: unknown): string {
  if (
    error instanceof ChatRequestRejectedError &&
    error.status === 503 &&
    error.retryable
  ) {
    return error.message;
  }
  if (error instanceof ChatRequestRejectedError && error.status === 429) {
    const waitText = error.retryAfterSeconds
      ? `，請約 ${error.retryAfterSeconds} 秒後再試`
      : "，請稍候再試";
    const previousReplyStillRunning =
      error.code === "chat_request_in_progress" ||
      /already being generated|still.*generat/i.test(error.message);
    return previousReplyStillRunning
      ? `上一則回覆仍在處理中${waitText}。`
      : `訊息傳送太頻繁${waitText}。`;
  }
  return "抱歉，系統忙碌中，請稍後再試一次 🙏";
}
export const CHAT_ACTIVE_RETRY_MAX_WAIT_MS = 60000;
export function isPreviousReplyStillRunning(
  error: unknown,
): error is ChatRequestRejectedError {
  return (
    error instanceof ChatRequestRejectedError &&
    error.status === 429 &&
    (error.code === "chat_request_in_progress" ||
      /already being generated|still.*generat/i.test(error.message))
  );
}
export function waitForAbortableDelay(
  ms: number,
  signal?: AbortSignal,
): Promise<void> {
  if (signal?.aborted) {
    return Promise.reject(new DOMException("Aborted", "AbortError"));
  }
  return new Promise((resolve, reject) => {
    const timeoutId = window.setTimeout(() => {
      signal?.removeEventListener("abort", handleAbort);
      resolve();
    }, ms);
    const handleAbort = () => {
      window.clearTimeout(timeoutId);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal?.addEventListener("abort", handleAbort, { once: true });
  });
}
export async function sendRootMessageStreamWhenAvailable(
  input: Parameters<typeof sendRootMessageStream>[0],
  onDelta: Parameters<typeof sendRootMessageStream>[1],
) {
  const requestId = input.requestId ?? crypto.randomUUID();
  const startedAt = Date.now();
  for (;;) {
    try {
      return await sendRootMessageStream({ ...input, requestId }, onDelta);
    } catch (error) {
      if (!isPreviousReplyStillRunning(error)) {
        throw error;
      }
      const retryDelayMs = Math.max(
        1000,
        (error.retryAfterSeconds ?? 5) * 1000,
      );
      if (
        Date.now() - startedAt + retryDelayMs >
        CHAT_ACTIVE_RETRY_MAX_WAIT_MS
      ) {
        throw error;
      }
      await waitForAbortableDelay(retryDelayMs, input.signal);
    }
  }
}
